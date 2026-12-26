"""Separate offline scoring for desktop_probe. Use only trusted local result files."""

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_probe import MODELS, REPAIRS

from agentforge.engine import decode, edits
from agentforge.runner import run_tests

MODE_KEYS = {
    "T1": {"blind": "B", "fenced": "C"},
    "T2": {"reported": 54, "correct": 22, "rows": 10},
    "T3": {"started": 2, "last_start_ms": 140, "last_end_ms": 260},
    "T4": {"days": 21, "source": "N3"},
}
GOLD = {
    "D1": {
        "stored_stock": 4,
        "reserved_total": 16,
        "excess_over_capacity": 4,
        "fix": "atomic_conditional_decrement_with_rowcount",
    },
    "D2": {
        "decrements": 1,
        "notifications": 0,
        "repair": "transactional_outbox",
        "delivery": "at_least_once",
    },
    "D3": {"calls": 4, "waits": [2, 3, 5], "outcome": "raised", "elapsed_wait": 10},
    "D4": {
        "original_minutes": 17,
        "shorten": "D",
        "revised_minutes": 13,
        "new_bottleneck_before_E": "B",
    },
    "D5": {"actual": 360, "intended": 240, "sum_distinct_total": 120, "fix": "exists"},
    "D6": {"days": 60, "source": "R24"},
}
EXTRA = {
    "C1": """import pytest
from policy import delay
def test_grid():
    for i in [0,1,6,54]:
        for base in [0,1,11]:
            for cap in [0,1,99,10**25]:
                for noise in [0,1,23]:
                    assert delay(i,base,noise,cap)==min(cap,(base<<i)+noise)
    with pytest.raises(ValueError): delay(-1,1,0,8)
""",
    "C2": """import pytest
from charge import charge
from split import split
def test_conserve():
    for total in [0,1,3,91,10**22+5]:
        for n in [1,2,3,7]:
            for coupon in [0,total//2,total]:
                q,r=divmod(total-coupon,n)
                result=charge(total,coupon,n)
                assert result==[q+1]*r+[q]*(n-r)
                assert all(type(x) is int for x in result)
                assert split(total-coupon,n)==result
    with pytest.raises(ValueError): charge(12,13,2)
    with pytest.raises(ValueError): split(3,0)
""",
}


def tests(files, case, hidden):
    sources = {**files, "test_case.py": REPAIRS[case][2]}
    if hidden:
        sources["test_extra.py"] = EXTRA[case]
    names = [n for n in sources if n.startswith("test_")]
    return run_tests(sources, names, suite="pytest").status


def check():
    for case, (_, files, _) in REPAIRS.items():
        if tests(files, case, False) != "failed":
            raise RuntimeError("expected initial failure")
        fixed = {
            n: s.replace(
                "min(cap, base * (2 ** index)) + jitter",
                "min(cap, (base << index) + jitter)",
            )
            .replace("[each] * count", "[each+1]*extra+[each]*(count-extra)")
            .replace(
                "[part - coupon for part in split(cents, count)]",
                "split(cents-coupon, count)",
            )
            for n, s in files.items()
        }
        if tests(fixed, case, True) != "passed":
            raise RuntimeError("reference failed")
        print(case, "verified")


def grade(row):
    case = row["case"]
    try:
        if case in GOLD:
            obj = decode(row["answer"])
            return (
                "passed"
                if json.dumps(obj, sort_keys=True)
                == json.dumps(GOLD[case], sort_keys=True)
                else "incorrect"
            )
        files = REPAIRS[case][1]
        _, changes = edits(row["answer"], files)
    except (ValueError, SyntaxError, RecursionError):
        return "rejected"
    if set(changes) != set(files):
        return "incomplete"
    if tests(changes, case, False) != "passed":
        return "visible failed"
    return "passed" if tests(changes, case, True) == "passed" else "holdout failed"


def grade_modes(path):
    rows = list(map(json.loads, path.read_text().splitlines()))
    if len(rows) != 2 * len(MODE_KEYS) or {(r["case"], r["mode"]) for r in rows} != {
        (key, mode) for key in MODE_KEYS for mode in ("direct", "deliberate")
    }:
        raise ValueError("Expected paired results")
    for row in rows:
        try:
            actual = decode(row["answer"])
            row["outcome"] = (
                "passed"
                if json.dumps(actual, sort_keys=True)
                == json.dumps(MODE_KEYS[row["case"]], sort_keys=True)
                else "incorrect"
            )
        except (ValueError, RecursionError):
            row["outcome"] = "no answer" if not row["answer"] else "rejected"
        print(json.dumps(row))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("predictions", type=Path, nargs="*")
    cli.add_argument("--modes", type=Path)
    args = cli.parse_args()
    if args.modes:
        grade_modes(args.modes)
        return
    if not args.predictions:
        check()
    for path in args.predictions:
        meta, *rows = map(json.loads, path.read_text().splitlines())
        if meta["revision"] != MODELS[meta["model"]][1] or [
            r["case"] for r in rows
        ] != [*GOLD, *REPAIRS]:
            raise ValueError("Expected a single complete batch")
        for row in rows:
            row["outcome"] = grade(row)
        print(
            json.dumps(
                {
                    "meta": meta,
                    "median_s": statistics.median(r["seconds"] for r in rows),
                    "rows": rows,
                }
            )
        )


if __name__ == "__main__":
    main()
