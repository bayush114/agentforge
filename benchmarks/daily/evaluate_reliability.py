"""Run one frozen reliability profile through the signed, sandboxed Mac worker."""

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "practical"))
from run_mac import run_batch


def attachment(files):
    return "\n\n".join(name + "\n" + contents for name, contents in files.items())


DEVELOPMENT = {
    "stream": (
        (
            "In this Node.js worker, what should a regression test for write returning false "
            "assert about the write count, drain and acknowledgment timing? "
            "Say whether the same bytes should be written again. Under 90 words."
        ),
        "The first write can return false. Inspect how the retry and drain interact.",
    ),
    "sqlite": (
        (
            "The SQLite WAL worker still gets SQLITE_BUSY_SNAPSHOT even if the sleep in reserve "
            "is longer. Why, and what check must be repeated before decrementing? Under 60 words."
        ),
        "The loop calls UPDATE on the connection that read the slots. Check the retry boundary.",
    ),
}


def development(profile, scenario):
    groups = json.loads((HERE / "scenarios.json").read_text())
    group = next(item for item in groups if item["id"] == scenario)
    files = group["files"]
    question, prior = DEVELOPMENT[scenario]
    # Keep the same visible history across the retrieval comparisons.
    history = [[group["turns"][0]["question"], prior]]
    return [
        {
            "id": f"{scenario}-{profile}",
            "question": question,
            "role": "Debug",
            "history": [] if profile == "no-history" else history,
            "reference_notes": profile != "no-notes",
            **(
                {"document": attachment(files)}
                if profile == "flat"
                else {"repository": files}
            ),
        }
    ]


def fresh():
    rows = []
    for group in json.loads((HERE / "reliability.json").read_text()):
        for n, turn in enumerate(group["turns"], 1):
            rows.append(
                {
                    "id": f"{group['id']}-{n}",
                    "thread": group["id"],
                    "document": attachment(group["files"]),
                    "question": turn["question"],
                    "reference_notes": False,
                    "daily_context": False,
                    "learning": "Standard",
                }
            )
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument(
        "profile", choices=("fresh", "combined", "no-notes", "flat", "no-history")
    )
    parser.add_argument("--dev-case", choices=tuple(DEVELOPMENT), default="stream")
    args = parser.parse_args()
    cases = (
        fresh() if args.profile == "fresh" else development(args.profile, args.dev_case)
    )
    histories = {} if args.profile == "fresh" else None
    os.umask(0o077)
    while cases:
        cases = run_batch(args.bundle, cases, False, histories)


if __name__ == "__main__":
    main()
