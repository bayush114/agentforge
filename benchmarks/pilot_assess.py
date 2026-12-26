"""Run synthetic prompts against the installed pilot worker. Quit the app first."""

import json
import subprocess
import sys
import time
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pilot_tasks import CASES


def pressure():
    return (
        subprocess.check_output(
            ["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"], text=True
        ).strip()
        == "1"
    )


def evaluate(key, bundle=None):
    home = Path.home()
    app = bundle or home / "Applications/AgentForge.app"
    code = app.resolve() / "Contents/Resources"
    env = home / "Library/Application Support/AgentForge/Runtime"
    hub = home / ".cache/huggingface/hub"
    python = env / "bin/python"
    args = ["/usr/bin/sandbox-exec"]
    for k, v in {
        "CODE": code,
        "ENV": env,
        "PYTHON": python.resolve(),
        "HUB": hub,
        "WEIGHTS9": hub / "models--mlx-community--Qwen3.5-9B-4bit",
        "WEIGHTS7": hub / "models--mlx-community--Qwen2.5-Coder-7B-Instruct-4bit",
    }.items():
        args.extend(["-D", f"{k}={v}"])
    args.extend(
        [
            "-f",
            str(code / "pilot/worker.sb"),
            str(python),
            "-BIu",
            str(code / "pilot/worker.py"),
        ]
    )
    settings = {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin",
        "HF_HUB_CACHE": str(hub),
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "TOKENIZERS_PARALLELISM": "false",
        "LANG": "en_US.UTF-8",
    }
    if not pressure():
        raise SystemExit("Pressure elevated before load")
    with subprocess.Popen(
        args,
        cwd=code,
        env=settings,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        inbox = Queue()

        def receive():
            for line in proc.stdout:
                inbox.put(line)
            inbox.put(None)

        Thread(target=receive, daemon=True).start()
        try:
            for case, question, document in CASES:
                start = checked = time.monotonic()
                print(
                    json.dumps(
                        {"question": question, "document": document, "model": key}
                    ),
                    file=proc.stdin,
                    flush=True,
                )
                result = {"case": case, "model": key, "answer": ""}
                while True:
                    now = time.monotonic()
                    if now - start > 120:
                        raise TimeoutError(case)
                    if now - checked > 0.5:
                        if not pressure():
                            raise SystemExit("Pressure elevated")
                        checked = now
                    try:
                        line = inbox.get(timeout=0.25)
                    except Empty:
                        continue
                    if not line:
                        raise RuntimeError("Unexpected worker exit")
                    event = json.loads(line)
                    if "role" in event:
                        result["role"] = event["role"]
                        result["selected"] = event["model"]
                    if "error" in event:
                        raise RuntimeError(event["error"])
                    if "delta" in event:
                        result["answer"] += event["delta"]
                    if "done" in event:
                        result.update(
                            wall=round(time.monotonic() - start, 3),
                            tokens=event["count"],
                            limited=event["limit"],
                        )
                        print(json.dumps(result), flush=True)
                        break
        finally:
            proc.kill()


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser()
    cli.add_argument("--model", choices=("9b", "7b", "Auto"))
    cli.add_argument("--bundle", type=Path, help="Trusted locally built AgentForge.app")
    args = cli.parse_args()
    for name in [args.model] if args.model else ["9b", "7b"]:
        evaluate(name, args.bundle)
