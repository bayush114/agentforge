"""Observe cold and warm prefill on two prior public prompts, outside the held-out set."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase-diagnostics"))
from observe import cases, run

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("diagnostics", type=Path)
    args = parser.parse_args()
    development = [case for case in cases(False) if case["id"] in {"uncertain", "sql"}]
    run(args.bundle, development, True, args.diagnostics, continue_on_length=True)
