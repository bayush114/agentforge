"""Bounded local admission and comparison with count-only phase diagnostics."""

import argparse
import json
import os
import re
import resource
import subprocess
import sys
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
from time import monotonic

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "expanded-mac"))
sys.path.insert(0, str(HERE.parent / "practical"))
from run import attachment, screening
from run_mac import memory, worker_launch

FIRST_DEADLINE = 420
WARM_DEADLINE = 180
IDLE_DEADLINE = 115
KNOWN_PHASES = {
    "python_ready", "bridge_open_start", "bridge_ready",
    "backend_start", "backend_done", "weights_start",
    "weights_done", "context_start", "context_done", "vocab_ready", "metal_library_compiled",
    "template_start", "template_done", "prefill_start",
    "prefill_batch", "prefill_done", "markers", "final_channel_open", "final_channel_closed",
}


def cases(screen):
    if screen:
        return [screening()]
    rows = json.loads((HERE / "questions.json").read_text())
    for row in rows:
        if files := row.pop("files", {}):
            row["document"] = attachment(files)
    return rows


def acceptable_thermal_status(report):
    keys = r"(?:CPU_(?:Speed|Scheduler)_Limit|CPU_(?:Power|Performance)_Limit)"
    bounds = re.findall(rf"{keys}\s*=\s*(\d+)", report)
    warnings = re.findall(
        r"^\s*(?:Thermal|Performance) warning level\s*[:=]\s*(\d+)",
        report,
        re.IGNORECASE | re.MULTILINE,
    )
    return all(int(x) >= 100 for x in bounds) and not any(map(int, warnings))


def thermal():
    return subprocess.check_output(
        ["/usr/bin/pmset", "-g", "therm"], text=True, timeout=3
    )


def stopped(now, start, last_progress, deadline, instrumented):
    if now - start >= deadline:
        return "deadline"
    if instrumented and now - last_progress >= IDLE_DEADLINE:
        return "no progress"
    return None


def print_row(row):
    print(json.dumps(row), flush=True)


def rss_gib():
    return round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 2**30, 3)


def turn(proc, inbox, case, history, first, initial_swap, instrumented):
    request = {k: v for k, v in case.items() if k not in ("id", "thread")}
    request.update(verify=False, history=history)
    proc.stdin.write(json.dumps(request) + "\n")
    proc.stdin.flush()
    start = last_progress = last_memory = last_thermal = monotonic()
    row = {"id": case["id"], "answer": "", "first_visible_s": None, "phases": {}}
    tokens = 0
    peak_delta = 0.0
    token_times = [None, None]
    deadline = FIRST_DEADLINE if first else WARM_DEADLINE
    while True:
        now = monotonic()
        status = stopped(now, start, last_progress, deadline, instrumented)
        if status:
            row["stop"] = status
            break
        if now - last_memory >= 0.5:
            pressure, swap = memory()
            peak_delta = max(peak_delta, swap - initial_swap)
            if pressure != 1 or swap - initial_swap > 512:
                row.update(stop="pressure", observed_pressure=pressure)
                break
            last_memory = now
        if now - last_thermal >= 2:
            if not acceptable_thermal_status(thermal()):
                row["stop"] = "thermal or CPU throttling"
                break
            last_thermal = now
        try:
            line = inbox.get(timeout=0.15)
        except Empty:
            continue
        if line is None:
            row["stop"] = "worker exit"
            break
        event = json.loads(line)
        received = monotonic()
        elapsed = round(received - start, 3)
        if phase := event.get("phase"):
            if phase in KNOWN_PHASES:
                times = row["phases"].setdefault(phase, {"first_s": elapsed, "count": 0})
                times.update(last_s=elapsed, count=times["count"] + 1)
                last_progress = received
                if phase == "markers":
                    row["markers"] = event["markers"]
        if (count := event.get("token_progress")) is not None and int(count) > tokens:
            tokens = int(count)
            if token_times[0] is None:
                token_times[0] = elapsed
            token_times[1] = elapsed
            last_progress = received
        if "role" in event:
            row.update(model=event["model"], role=event["role"])
        if "ready" in event:
            row.update(ready_s=elapsed, prompt_tokens=event.get("prompt"))
            last_progress = received
        if delta := event.get("delta"):
            if row["first_visible_s"] is None and delta.strip():
                row["first_visible_s"] = elapsed
            row["answer"] += delta
        if event.get("error"):
            row["stop"] = "worker error"
            break
        if event.get("done"):
            row.update(
                stop="length" if event.get("limit") else "complete",
                generated_tokens=event["count"],
                format=event.get("format"),
            )
            break
    row.update(
        seconds=round(monotonic() - start, 3),
        observed_tokens=tokens if instrumented else None,
        first_sample_s=token_times[0],
        last_sample_s=token_times[1],
        peak_swap_delta_mib=round(peak_delta, 2),
    )
    if tokens > 1 and token_times[1] > token_times[0]:
        row["decode_tokens_per_s"] = round(
            (tokens - 1) / (token_times[1] - token_times[0]), 3
        )
    return row


def run(bundle, turns, instrumented, diagnostics, *, continue_on_length=False):
    os.umask(0o077)
    args, cwd, env = worker_launch(bundle)
    initial_level, initial_swap = memory()
    if initial_level != 1 or not acceptable_thermal_status(thermal()):
        raise SystemExit("Resource guard before worker launch")
    histories = {}
    failure = None
    launch = monotonic()
    with (
        diagnostics.open("x") as diagnostic,
        subprocess.Popen(
            args, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True,
        ) as proc,
    ):
        inbox = SimpleQueue()

        def receive():
            try:
                for line in proc.stdout:
                    inbox.put(line)
            finally:
                inbox.put(None)

        def receive_native():
            for line in proc.stderr:
                elapsed = monotonic() - launch
                diagnostic.write(f"{elapsed:.3f} | {line}")
                if "ggml_metal_library_compile_all: compiled " in line:
                    inbox.put('{"phase":"metal_library_compiled"}')

        Thread(target=receive, daemon=True).start()
        native_reader = Thread(target=receive_native, daemon=True)
        native_reader.start()
        try:
            for i, case in enumerate(turns):
                thread = case.get("thread")
                history = histories.setdefault(thread, []) if thread else []
                row = turn(proc, inbox, case, history, i == 0, initial_swap, instrumented)
                print_row(row)
                if continue_on_length and row["stop"] == "length":
                    continue
                if row["stop"] != "complete" or not row["answer"].strip():
                    failure = f"Stopped at {case['id']} ({row['stop']}, {row['observed_tokens']} sampled tokens)"
                    break
                if thread:
                    history.append([case["question"], row["answer"]])
        finally:
            proc.kill()
            proc.wait()
            native_reader.join(timeout=3)
            level, swap = memory()
            print(
                json.dumps({
                    "peak_child_rss_gib": rss_gib(),
                    "pressure_after_unload": level,
                    "final_swap_delta_mib": round(swap - initial_swap, 2),
                }),
                file=sys.stderr,
            )
    if failure:
        raise SystemExit(failure)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--screen", action="store_true")
    parser.add_argument("--instrumented", action="store_true")
    parser.add_argument("--diagnostics", required=True, type=Path)
    opts = parser.parse_args()
    run(opts.bundle, cases(opts.screen), opts.instrumented, opts.diagnostics)


if __name__ == "__main__":
    main()
