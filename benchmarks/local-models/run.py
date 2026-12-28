"""Use the installed signed worker or an isolated Glimmer trial bundle."""

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "practical"))
from run_mac import run_batch


def public_case():
    # A public regression prompt is only used to validate the setup.
    case = json.loads((HERE.parent / "daily" / "scenarios.json").read_text())[1]
    document = "\n\n".join(name + "\n" + text for name, text in case["files"].items())
    return {
        "id": "public-screen",
        "question": case["turns"][0]["question"],
        "document": document,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--screen", action="store_true")
    args = parser.parse_args()
    cases = (
        [public_case()]
        if args.screen
        else json.loads((HERE / "questions.json").read_text())
    )
    os.umask(0o077)
    histories = {}
    while cases:
        cases = run_batch(args.bundle, cases, True, histories)


if __name__ == "__main__":
    main()
