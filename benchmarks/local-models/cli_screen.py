"""Compare one public prompt with pinned llama-completion and the same GPT-OSS weights."""

import argparse
import json
import os
import re
import resource
import struct
import subprocess
import sys
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import public_case
from run_mac import memory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pilot import native, worker


def render_prompt(weights):
    marker = b"tokenizer.chat_template"
    with weights.open("rb") as source:
        data = source.read(32 * 1024**2)
    offset = data.index(marker) + len(marker)
    kind, size = struct.unpack_from("<IQ", data, offset)
    if data[:4] != b"GGUF" or kind != 8 or not 0 < size <= 100_000:
        raise ValueError("Pinned GGUF chat template is missing")
    template = data[offset + 12 : offset + 12 + size].decode()
    request = public_case()
    role, _ = worker.route(request, ["oss-native"])
    messages, _ = worker.prepare(request, role, lambda value: value)
    return native.render(template, messages, "")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("release_folder", type=Path)
    args = parser.parse_args()
    release = args.release_folder.resolve()
    cli = release / "llama-completion"
    runtime = Path.home() / "Library/Application Support/AgentForge/Runtime"
    weights = runtime / "gguf/oss-native.gguf"
    os.umask(0o077)
    prompt = release / "agentforge-synthetic-screen.txt"
    with prompt.open("x") as stream:
        stream.write(render_prompt(weights))
    bindings = {
        "CODE": release,
        "ENV": runtime,
        "PYTHON": cli,
        "HUB": release,
        "WEIGHTS9": release,
        "WEIGHTS7": release,
    }
    command = ["/usr/bin/sandbox-exec"]
    for label, path in bindings.items():
        command.extend(["-D", f"{label}={path}"])
    command += [
        "-f",
        str(ROOT / "pilot/worker.sb"),
        str(cli),
        "-m",
        str(weights),
        "-f",
        str(prompt),
        "-no-cnv",
        "-sp",
        "--no-display-prompt",
        "--no-warmup",
        "-c",
        "6144",
        "-n",
        "1536",
        "-b",
        "128",
        "-ub",
        "128",
        "-t",
        "4",
        "-tb",
        "4",
        "-ngl",
        "999",
        "-ncmoe",
        "99",
        "-fa",
        "on",
        "--temp",
        "0",
    ]
    pressure, swap = memory()
    if pressure != 1:
        raise SystemExit("Memory guard before launch")
    started = monotonic()
    status, output = "complete", ""
    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        text=True,
        cwd=release,
        env={"PATH": "/usr/bin:/bin", "HOME": str(release), "LANG": "en_US.UTF-8"},
    ) as child:
        while True:
            try:
                output, _ = child.communicate(timeout=0.5)
                break
            except subprocess.TimeoutExpired:
                level, used = memory()
                if level != 1 or used - swap > 512 or monotonic() - started > 120:
                    status = (
                        "pressure" if level != 1 or used - swap > 512 else "timeout"
                    )
                    child.kill()
                    child.communicate()
                    break
    if child.returncode and status == "complete":
        status = "worker exit"
    # Raw stream stays in memory. Only the declared user-facing segment is recorded.
    final = re.search(
        r"<\|channel\|>\s*final\s*<\|message\|>(.*?)(?:<\||\Z)", output, re.DOTALL
    )
    if not final and status == "complete":
        status = "no final segment"
    print(
        json.dumps(
            {
                "id": "public-screen",
                "stop": status,
                "answer": final.group(1).strip()
                if final and status == "complete"
                else "",
                "seconds": round(monotonic() - started, 3),
                "peak_rss_gib": round(
                    resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 2**30, 3
                ),
                "final_swap_delta_mib": round(memory()[1] - swap, 2),
            }
        )
    )


if __name__ == "__main__":
    main()
