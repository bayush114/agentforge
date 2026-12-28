"""Run one public prefill calibration case on a prepared local bridge."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase-diagnostics"))
from observe import cases, run


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("trial_bundle", type=Path)
    cli.add_argument("diagnostics", type=Path)
    args = cli.parse_args()
    case = next(case for case in cases(False) if case["id"] == "trace")
    run(args.trial_bundle, [case], True, args.diagnostics)


if __name__ == "__main__":
    main()
