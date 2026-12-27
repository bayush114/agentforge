"""Run the sealed packet through the exact installed Mac release worker."""

import argparse
import os
import sys
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).resolve().parent),
    str(Path(__file__).resolve().parents[1] / "practical"),
]
from packet import load
from run_mac import run_batch


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("packet", type=Path)
    cli.add_argument(
        "--app", type=Path, default=Path.home() / "Applications/AgentForge.app"
    )
    args = cli.parse_args()
    cases = [
        {"id": case["id"], "question": case["question"]} for case in load(args.packet)
    ]
    os.umask(0o077)
    while cases:
        cases = run_batch(args.app, cases, False)


if __name__ == "__main__":
    main()
