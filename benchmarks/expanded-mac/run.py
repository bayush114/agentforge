"""Run a frozen expanded Mac comparison through a read-only benchmark worker."""

import argparse
import json
import os
import sys
from contextlib import nullcontext
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "practical"))
from run_mac import run_batch


def attachment(files):
    return "\n\n".join(f"{name}\n{text}" for name, text in files.items())


def screening():
    prior = json.loads((HERE.parent / "daily" / "scenarios.json").read_text())[1]
    return {
        "id": "public-screen",
        "question": prior["turns"][0]["question"],
        "document": attachment(prior["files"]),
    }


def fresh_cases():
    cases = json.loads((HERE / "questions.json").read_text())
    for case in cases:
        if files := case.pop("files", {}):
            case["document"] = attachment(files)
    return cases


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("bundle", type=Path)
    cli.add_argument("--screen", action="store_true")
    cli.add_argument("--worker-stderr", type=Path, help="New private raw diagnostic file")
    options = cli.parse_args()
    os.umask(0o077)
    cases = [screening()] if options.screen else fresh_cases()
    histories = {}
    diagnostic = options.worker_stderr
    with (diagnostic.open("x") if diagnostic else nullcontext()) as raw_errors:
        while cases:
            cases = run_batch(
                options.bundle,
                cases,
                True,
                histories,
                worker_stderr=raw_errors,
                require_complete=options.screen,
            )


if __name__ == "__main__":
    main()
