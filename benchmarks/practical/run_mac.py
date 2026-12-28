"""Send only the frozen synthetic questions to one signed Mac worker."""

import argparse
import json
import os
import re
import resource
import subprocess
import sys
import threading
from pathlib import Path
from queue import Empty, Queue
from time import monotonic

HERE = Path(__file__).resolve().parent


def memory():
    pressure, swap = subprocess.check_output(
        [
            "/usr/sbin/sysctl",
            "-n",
            "kern.memorystatus_vm_pressure_level",
            "vm.swapusage",
        ],
        text=True,
    ).splitlines()
    return int(pressure), float(re.search(r"used = ([\d.]+)M", swap)[1])


def worker_launch(app):
    code = app.resolve() / "Contents/Resources"
    home = Path.home()
    runtime = home / "Library/Application Support/AgentForge/Runtime"
    hub = home / ".cache/huggingface/hub"
    python = runtime / "bin/python"
    args = ["/usr/bin/sandbox-exec"]
    for key, path in {
        "CODE": code,
        "ENV": runtime,
        "PYTHON": python.resolve(),
        "HUB": hub,
        "WEIGHTS9": hub / "models--mlx-community--Qwen3.5-9B-4bit",
        "WEIGHTS7": hub / "models--mlx-community--Qwen2.5-Coder-7B-Instruct-4bit",
    }.items():
        args += ["-D", f"{key}={path}"]
    args += [
        "-f",
        str(code / "pilot/worker.sb"),
        str(python),
        "-BIu",
        str(code / "pilot/worker.py"),
    ]
    env = {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin",
        "HF_HUB_CACHE": str(hub),
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "TOKENIZERS_PARALLELISM": "false",
        "LANG": "en_US.UTF-8",
    }
    return args, code, env


def run_batch(
    app, cases, no_verify, histories=None, *, worker_stderr=None, require_complete=False
):
    args, code, env = worker_launch(app)
    pressure, swap = memory()
    if pressure != 1:
        raise SystemExit("Memory guard before launch")
    with subprocess.Popen(
        args,
        cwd=code,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL if worker_stderr is None else worker_stderr,
        text=True,
    ) as proc:
        inbox = Queue()

        def receive():
            for line in proc.stdout:
                inbox.put(line)
            inbox.put(None)

        threading.Thread(target=receive, daemon=True).start()
        try:
            for position, case in enumerate(cases):
                start = monotonic()
                last = start
                req = {k: v for k, v in case.items() if k not in {"id", "thread"}}
                thread = case.get("thread")
                if histories is not None and thread is not None:
                    req["history"] = histories.setdefault(thread, [])
                if no_verify:
                    req["verify"] = False
                proc.stdin.write(json.dumps(req) + "\n")
                proc.stdin.flush()
                row = {"id": case["id"], "answer": "", "first_s": None}
                while True:
                    now = monotonic()
                    if now - start > 120:
                        row["stop"] = "timeout"
                        break
                    if now - last >= 0.5:
                        pressure, used = memory()
                        if pressure != 1 or used - swap > 512:
                            row["stop"] = "pressure"
                            break
                        last = now
                    try:
                        line = inbox.get(timeout=0.2)
                    except Empty:
                        continue
                    if line is None:
                        row["stop"] = "worker exit"
                        break
                    event = json.loads(line)
                    if "role" in event:
                        row.update(role=event["role"], model=event["model"])
                    if "ready" in event:
                        row["note"] = event["note"]
                        if "prompt" in event:
                            row["prompt_tokens"] = event["prompt"]
                    if "repository_sources" in event:
                        row["repository_evidence"] = True
                    if "sources" in event:
                        row["reference_evidence"] = True
                    if "verification" in event:
                        row["verified_example"] = True
                    if "citations" in event:
                        row["citation_warning"] = True
                    if "delta" in event:
                        if row["first_s"] is None and event["delta"].strip():
                            row["first_s"] = round(monotonic() - start, 3)
                        row["answer"] += event["delta"]
                    if "error" in event:
                        row["stop"] = "error"
                        break
                    if event.get("done"):
                        row.update(
                            stop="length" if event["limit"] else "complete",
                            tokens=event["count"],
                            format=event.get("format"),
                        )
                        break
                row["seconds"] = round(monotonic() - start, 3)
                print(json.dumps(row), flush=True)
                if (
                    histories is not None
                    and thread is not None
                    and row["stop"] == "complete"
                    and row["answer"].strip()
                ):
                    histories[thread].append([req["question"], row["answer"]])
                if require_complete and (
                    row["stop"] != "complete" or not row["answer"].strip()
                ):
                    raise SystemExit(
                        f"Incomplete screen at {case['id']}. Keep partial results."
                    )
                if row["stop"] == "timeout":
                    return cases[position + 1 :]
                if row["stop"] not in {"complete", "length"}:
                    raise SystemExit(f"Stopped at {case['id']}. Keep partial results.")
        finally:
            proc.kill()
            proc.wait()
            print(
                json.dumps(
                    {
                        "peak_rss_gib": round(
                            resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
                            / 2**30,
                            3,
                        ),
                        "final_swap_delta_mib": round(memory()[1] - swap, 2),
                    }
                ),
                file=sys.stderr,
            )

    return []


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--no-verify", action="store_true")
    args = parser.parse_args()
    questions = json.loads((HERE / "questions.json").read_text())
    if args.only:
        if not set(args.only) <= {q["id"] for q in questions}:
            parser.error("Unknown question")
        questions = [q for q in questions if q["id"] in args.only]
    os.umask(0o077)
    while questions:
        questions = run_batch(args.bundle, questions, args.no_verify)
