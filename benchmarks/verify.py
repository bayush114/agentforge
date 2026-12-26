"""Verify failing inputs, reference repairs and held-out checks without inference."""

import argparse
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).resolve().parent),
    str(Path(__file__).resolve().parents[1]),
]
from portfolio import check, exercise, install, load_sources

from agentforge.runner import run_tests


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--projects", type=Path, required=True)
    args = cli.parse_args()
    for case in ("J5", "J6", "N5", "N6"):
        _, files, hidden = exercise(
            case,
            load_sources(
                args.projects, "job-compass" if case.startswith("J") else "next-set"
            ),
        )
        suite = "pytest" if case.startswith("J") else "node"
        test = list(files)[-1]
        bad = run_tests(files, [test], suite=suite)
        if bad.status != "failed":
            raise RuntimeError(case + " expected a red test, saw " + bad.status)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            install(root, files)
            for n, s in files.items():
                if case == "J5" and n == "identity.py":
                    s = s.replace('.split("?")[0]', '.split("?")[0].split("#")[0]')
                if case == "J6" and n in ("identity.py", "feeds.py"):
                    s = s.replace(
                        '+ d["source_id"]', '+ d["source_id"].strip()'
                    ).replace(
                        "source_id=str(raw_id),", "source_id=str(raw_id).strip(),"
                    )
                if case == "N5" and n == "upload.ts":
                    s = s.replace(
                        "JSON.stringify(clean).length",
                        "encoder.encode(JSON.stringify(clean)).length",
                    )
                if case == "N6":
                    if n == "progress.ts":
                        s = s.replace("s=>s.reps>=", "s=>s.done&&s.reps>=")
                    if n == "repeat.ts":
                        s = s.replace(
                            "increase?s.weight", "increase&&s.increase?s.weight"
                        )
                (root / n).write_text(s)
            good = run_tests(
                {n: (root / n).read_text() for n in files}, [test], suite=suite
            )
            if good.status != "passed" or not check(
                root, case, files, hidden, "applied"
            ):
                raise RuntimeError(case + " reference repair failed")
            print(
                case,
                sum(len(x.encode()) for x in files.values()),
                "bytes, red then green including holdout",
            )


if __name__ == "__main__":
    main()
