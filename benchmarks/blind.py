"""Prepare anonymous read pairs after both runs. Keep the label key closed until graded."""

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reliability import CASES, READ
from score_v1 import RUBRICS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--key", type=Path, required=True)
    args = parser.parse_args()
    batches = {}
    for name, path in (("baseline", args.before), ("candidate", args.after)):
        rows = [json.loads(row) for row in path.read_text().splitlines()]
        if [row["id"] for row in rows] != list(CASES):
            raise ValueError("Grade complete batches only")
        batches[name] = {row["id"]: row.get("answer", "") for row in rows}
    key = {}
    rng = random.SystemRandom()
    with args.key.open("x") as output:
        for case, (_, question) in READ.items():
            order = list(batches)
            rng.shuffle(order)
            key[case] = order
            print(case, question)
            print("Criteria", RUBRICS[case])
            for label, name in zip("AB", order, strict=True):
                print(label, json.dumps(batches[name][case]))
        json.dump(key, output)


if __name__ == "__main__":
    main()
