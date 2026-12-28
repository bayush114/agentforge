"""Feed frozen synthetic cases to the prior macOS worker and safety monitor."""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase-diagnostics"))
from observe import cases as previous_cases
from observe import run


def tuning_cases():
    public = previous_cases(True)
    previous = {case["id"]: case for case in previous_cases(False)}
    return [*public, *(previous[case_id] for case_id in ("trace", "follow", "deadlock"))]


def heldout_cases():
    questions = json.loads((HERE / "questions.json").read_text())
    # Evaluation tags and the rubric stay outside the isolated worker request.
    return [
        {name: value for name, value in question.items() if name != "tier"}
        for question in questions
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--tune", action="store_true")
    parser.add_argument("--instrumented", action="store_true")
    parser.add_argument("--diagnostics", required=True, type=Path)
    opts = parser.parse_args()
    run(
        opts.bundle, tuning_cases() if opts.tune else heldout_cases(),
        opts.instrumented, opts.diagnostics, continue_on_length=not opts.tune,
    )


if __name__ == "__main__":
    main()
