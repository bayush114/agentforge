"""Local export and anonymous review for human-operated subscription comparisons."""

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scaling"))
from packet import digest
from score import blind

PROMPTS = "35adc67d31c73daec0fddd6069f0f18b1fbc729751e9968e48f8d6e06aabbb51"
RUBRIC = "3cac0eac5138080ecc2d9429bee4955af9c1f5012328c5023dfb375499ad5994"
INSTRUCTION = "Answer as a hands-on engineer. Use the supplied facts. Show the evidence and relevant uncertainty. Keep the answer practical."


def read(path, sha):
    if digest(path) != sha:
        raise ValueError("Manual comparison file does not match the frozen digest")
    return json.loads(path.read_text())


def main():
    cli = argparse.ArgumentParser()
    sub = cli.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export")
    export.add_argument("packet", type=Path)
    review = sub.add_parser("blind")
    review.add_argument("packet", type=Path)
    review.add_argument("rubric", type=Path)
    review.add_argument("out", type=Path)
    review.add_argument("runs", nargs="+", type=Path)
    args = cli.parse_args()
    cases = read(args.packet, PROMPTS)
    if args.command == "export":
        print("# Manual subscription comparison\n")
        for case in cases:
            print(
                f"## {case['id']}\n\n````text\n{INSTRUCTION}\n\n{case['question']}\n````\n"
            )
    else:
        rubric = read(args.rubric, RUBRIC)
        if set(rubric) != {case["id"] for case in cases}:
            raise ValueError("Rubric and prompts do not match")
        os.umask(0o077)
        blind(cases, rubric, args.runs, args.out, verify=False)


if __name__ == "__main__":
    main()
