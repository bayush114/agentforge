"""Plan for free. Execute an exact approved synthetic trial only with explicit opt-in."""

import argparse
import json
import os
import signal
import sys
import time
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from budget import budget, cost, intent, plan
from packet import MAX_INPUT_TOKENS, OUTPUT_TOKENS, load, messages
from runpod import Runpod, atomic_json, run
from transport import APIError, request

ANTHROPIC = "https://api.anthropic.com/v1/messages"


def credential(name):
    value = os.environ.get(name)
    if not value or "\r" in value or "\n" in value:
        raise ValueError(f"Set {name} in your local environment after approval")
    return value


def visible(text):
    if not isinstance(text, str) or any(
        tag in text for tag in ("<think>", "</think>", "<|channel|>")
    ):
        return ""
    return text


def write(file, row):
    print(json.dumps(row, ensure_ascii=True), file=file, flush=True)
    os.fsync(file.fileno())


def gpu_collect(send, cases, out):
    def collect(url, key, gpu, deadline, created):
        headers = (f"Authorization: Bearer {key}",)
        while time.monotonic() + 125 < deadline:
            try:
                send("GET", url + "/health", timeout=8)
            except APIError:
                time.sleep(4)
                continue
            break
        else:
            raise RuntimeError("GPU setup exceeded the approved window")
        # Prove the exposed completion service requires authorization without issuing inference.
        try:
            send("GET", url + "/v1/models", timeout=8)
        except APIError as e:
            if e.status not in {"401", "403"}:
                raise
        else:
            raise RuntimeError("Model endpoint did not require authorization")
        model = gpu["model"]
        data = send("GET", url + "/v1/models", headers=headers)
        if [entry["id"] for entry in data["data"]] != [model]:
            raise RuntimeError("Unexpected model on trial pod")
        atomic_json(
            out / (gpu["id"] + ".runtime.json"),
            {
                "setup_s": round(time.monotonic() - created, 3),
                "model": model,
                "artifacts": [artifact["digest"] for artifact in gpu["artifacts"]],
            },
        )
        with (out / (gpu["id"] + ".jsonl")).open("x") as file:
            for case in cases:
                if time.monotonic() + 125 >= deadline:
                    raise RuntimeError(
                        "Remaining GPU lease cannot cover another request"
                    )
                started = time.monotonic()
                try:
                    result = send(
                        "POST",
                        url + "/v1/chat/completions",
                        headers=headers,
                        timeout=120,
                        payload={
                            "model": model,
                            "messages": messages(case["question"]),
                            "max_tokens": OUTPUT_TOKENS,
                            "temperature": 0,
                            "seed": 42,
                            "stream": False,
                            "reasoning_format": "deepseek",
                        },
                    )
                    (choice,) = result["choices"]
                    usage = result.get("usage", {})
                    if result["model"] != model:
                        raise RuntimeError("Model changed")
                    stop = {"stop": "complete", "length": "length"}.get(
                        choice["finish_reason"], "error"
                    )
                    row = {
                        "answer": visible(choice["message"].get("content")),
                        "stop": stop,
                        "tokens": usage.get("completion_tokens"),
                        "input_tokens": usage.get("prompt_tokens"),
                    }
                except (APIError, KeyError, RuntimeError, TypeError, ValueError):
                    write(
                        file,
                        {
                            "id": case["id"],
                            "answer": "",
                            "stop": "error",
                            "seconds": round(time.monotonic() - started, 3),
                        },
                    )
                    raise
                write(
                    file,
                    row
                    | {
                        "id": case["id"],
                        "seconds": round(time.monotonic() - started, 3),
                        "model": model,
                    },
                )

    return collect


def claude_preflight(models, cases, key, send=request):
    headers = (f"x-api-key: {key}", "anthropic-version: 2023-06-01")
    receipts = {}
    for model in models:
        packet = []
        for case in cases:
            message = {
                "model": model["model"],
                "system": messages(case["question"])[0]["content"],
                "messages": messages(case["question"])[1:],
            }
            # Count Tokens is free. The count may differ slightly from billed usage.
            counted = send(
                "POST", ANTHROPIC + "/count_tokens", headers=headers, payload=message
            )
            count = counted["input_tokens"]
            if type(count) is not int or not 0 < count <= MAX_INPUT_TOKENS - 128:
                raise RuntimeError("Prompt exceeds Claude preflight input budget")
            packet.append((case["id"], message, count))
        receipts[model["id"]] = packet
    return headers, receipts


def claude_run(model, packet, headers, out, send=request):
    limit = cost(model, MAX_INPUT_TOKENS, OUTPUT_TOKENS) * len(packet)
    spent = Decimal(0)
    with (out / (model["id"] + ".jsonl")).open("x") as file:
        for case_id, message, count in packet:
            if spent + cost(model, MAX_INPUT_TOKENS, OUTPUT_TOKENS) > limit:
                raise RuntimeError("Claude spending limit would be exceeded")
            started = time.monotonic()
            try:
                response = send(
                    "POST",
                    ANTHROPIC,
                    headers=headers,
                    timeout=120,
                    payload=message
                    | {
                        "max_tokens": OUTPUT_TOKENS,
                        "thinking": {"type": "adaptive"},
                        "output_config": {"effort": "low"},
                    },
                )
                usage = response["usage"]
                input_tokens = usage["input_tokens"]
                output_tokens = usage["output_tokens"]
                if any(
                    usage.get(k, 0)
                    for k in ("cache_creation_input_tokens", "cache_read_input_tokens")
                ):
                    raise RuntimeError("Unexpected cache billing")
                spend = cost(model, input_tokens, output_tokens)
                if (
                    response["model"] != model["model"]
                    or not 0 <= output_tokens <= OUTPUT_TOKENS
                    or not 0 < input_tokens <= MAX_INPUT_TOKENS
                ):
                    raise RuntimeError(
                        "Claude returned an unexpected model or token usage"
                    )
                spent += spend
                final = "\n".join(
                    b["text"] for b in response["content"] if b["type"] == "text"
                )
                stop = {
                    "end_turn": "complete",
                    "stop_sequence": "complete",
                    "max_tokens": "length",
                }.get(response["stop_reason"], "error")
            except (APIError, KeyError, RuntimeError, TypeError, ValueError):
                write(
                    file,
                    {
                        "id": case_id,
                        "answer": "",
                        "stop": "error",
                        "seconds": round(time.monotonic() - started, 3),
                        "billing_uncertain": True,
                    },
                )
                raise
            write(
                file,
                {
                    "id": case_id,
                    "model": response["model"],
                    "answer": visible(final),
                    "stop": stop,
                    "seconds": round(time.monotonic() - started, 3),
                    "counted_input_tokens": count,
                    "input_tokens": input_tokens,
                    "tokens": output_tokens,
                    "estimated_usd": str(spend),
                },
            )


def stop_signal(_signum, _frame):
    raise KeyboardInterrupt


def main(argv=None):
    cli = argparse.ArgumentParser()
    cmd = cli.add_subparsers(dest="command", required=True)
    cmd.add_parser("plan")
    execute = cmd.add_parser("execute")
    execute.add_argument("--packet", type=Path, required=True)
    execute.add_argument("--out", type=Path, required=True)
    execute.add_argument("--approved-plan", required=True)
    execute.add_argument(
        "--leg", choices=("all", "gpu48", "gpu80", "sonnet", "opus"), default="all"
    )
    cleanup = cmd.add_parser("cleanup")
    cleanup.add_argument("journal", type=Path)
    args = cli.parse_args(argv)
    spec = plan()
    limits = budget(spec)
    if args.command == "plan":
        print(
            json.dumps(
                {
                    "approval_id": intent(spec),
                    "limits": limits,
                    "stages": ["Mac offline", "48 GB", "80 GB", "Sonnet", "Opus"],
                    "side_effects": False,
                },
                indent=2,
            )
        )
        return
    os.umask(0o077)
    if args.command == "cleanup":
        Runpod(credential("RUNPOD_API_KEY")).clean(args.journal)
        return
    if args.approved_plan != intent(spec):
        cli.error("The approval fingerprint must match the exact trial plan")
    cases = load(args.packet)
    gpu = [r for r in spec["gpu"] if args.leg in ("all", r["id"])]
    models = [r for r in spec["claude"] if args.leg in ("all", r["id"])]
    if args.out.exists():
        raise ValueError("Choose a new output directory")
    runpod = Runpod(credential("RUNPOD_API_KEY")) if gpu else None
    if models:
        headers, packets = claude_preflight(
            models, cases, credential("ANTHROPIC_API_KEY")
        )
    # This lock is kept after failure or completion. Deliberately allocate a new
    # approval ID before any future trial with additional billed attempts.
    state = Path.home() / ".agentforge-scaling"
    state.mkdir(mode=0o700, exist_ok=True)
    if state.is_symlink() or state.stat().st_mode & 0o077:
        raise RuntimeError("Trial lock directory must be private")

    def reserve(leg):
        lock = state / (args.approved_plan + "-" + leg)
        with lock.open("x") as file:
            file.write(str(args.out.resolve()) + "\n")

    for item in [*gpu, *models]:
        if (state / (args.approved_plan + "-" + item["id"])).exists():
            raise ValueError("This leg already has a paid-attempt lock")
    if runpod:
        for leg in gpu:
            runpod.quote(leg)
    args.out.mkdir(mode=0o700, parents=False)
    (args.out / "approval.json").write_text(
        json.dumps(
            {
                "id": args.approved_plan,
                "included_legs": [item["id"] for item in [*gpu, *models]],
                "limits": limits,
            },
            indent=2,
        )
        + "\n"
    )
    signal.signal(signal.SIGTERM, stop_signal)
    if runpod:
        for leg in gpu:
            run(
                runpod,
                spec,
                leg,
                args.out,
                gpu_collect(request, cases, args.out),
                reserve=reserve,
            )
    for model in models:
        reserve(model["id"])
        claude_run(model, packets[model["id"]], headers, args.out)


if __name__ == "__main__":
    main()
