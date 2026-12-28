"""Play fresh, synthetic multi-turn cases through the signed Mac worker."""

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "practical"))
from run_mac import run_batch


def main():
    args = argparse.ArgumentParser()
    args.add_argument("bundle", type=Path)
    args.add_argument("mode", choices=("baseline", "pilot"))
    args.add_argument("--scenario", choices=("sqlite", "stream"))
    opts = args.parse_args()
    scenarios = json.loads((HERE / "scenarios.json").read_text())
    cases = []
    for group in scenarios:
        if opts.scenario and group["id"] != opts.scenario:
            continue
        files = group["files"]
        context = (
            {
                "document": "\n\n".join(
                    name + "\n" + code for name, code in files.items()
                ),
                "reference_notes": True,
            }
            if opts.mode == "baseline"
            else {"repository": files, "reference_notes": True, "daily_context": True}
        )
        for i, turn in enumerate(group["turns"], 1):
            cases.append(
                {
                    "id": f"{group['id']}-{i}",
                    "thread": group["id"],
                    "question": turn["question"],
                    **context,
                }
            )
    os.umask(0o077)
    histories = {}
    while cases:
        cases = run_batch(opts.bundle, cases, False, histories)


if __name__ == "__main__":
    main()
