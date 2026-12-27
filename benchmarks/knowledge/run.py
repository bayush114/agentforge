"""First-use documentation trials through the signed sandboxed Mac worker."""

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "practical"))
from run_mac import run_batch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("mode", choices=("baseline", "notes", "effort"))
    args = parser.parse_args()
    questions = json.loads((HERE / "questions.json").read_text())
    cases = [
        {
            "id": q["id"],
            "question": q["question"].strip(),
            "model": "oss-native",
            "reference_notes": args.mode != "baseline",
        }
        for q in questions
        if q["live"]
        and (args.mode != "effort" or q["id"] in ("index", "deadline", "etag"))
    ]
    os.umask(0o077)
    while cases:
        cases = run_batch(args.bundle, cases, False)


if __name__ == "__main__":
    main()
