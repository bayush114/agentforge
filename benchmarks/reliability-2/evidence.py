"""Summarize trusted synthetic predictions without copying model text, logs or file paths."""

import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from desktop_grade import GOLD, MODE_KEYS
from score import grade, references

from agentforge.engine import decode


def assess(row, truth):
    if row["case"] in GOLD or row["case"] in MODE_KEYS:
        try:
            predicted = decode(row["answer"])
        except (ValueError, RecursionError):
            return False, False
        exact = predicted == truth
        shape = isinstance(predicted, dict)
    else:
        exact, shape = grade(row["answer"], truth)
    return exact and row["stop"] in ("stop", "local"), shape


def subset(rows, truth):
    assert len({r["case"] for r in rows}) == len(rows)
    values = []
    for r in rows:
        exact, formatted = assess(r, truth[r["case"]])
        values.append(
            [
                r["case"],
                exact,
                formatted,
                r["stop"],
                r.get("input"),
                r["generated"],
                None if r["first_s"] is None else round(r["first_s"], 5),
                round(r["wall_s"], 5),
            ]
        )
    times = sorted(r["wall_s"] for r in rows)
    measured = [r for r in rows if r["backend"] != "local"]
    first = [r["first_s"] for r in rows if r["first_s"] is not None]
    return {
        "n": len(rows),
        "correct": sum(v[1] for v in values),
        "format": sum(v[2] for v in values),
        "load_s": max(r["load_s"] for r in rows),
        "median_to_visible_s": round(statistics.median(first), 4) if first else None,
        "median_wall_s": round(statistics.median(times), 4),
        "p95_wall_s": round(times[math.ceil(0.95 * len(times)) - 1], 4),
        "peak_process_gib": max((r["maxrss_gib"] for r in measured), default=None),
        "max_swap_growth_mib": max([0] + [r["swap_delta_mib"] for r in measured]),
        "normal_after_all": all(r["pressure"] == 1 for r in measured),
        "cases": values,
    }


def report(paths):
    out = {
        "columns": [
            "case",
            "exact_complete",
            "format",
            "finish",
            "prompt_tokens",
            "generated_tokens",
            "first_s",
            "wall_s",
        ],
        "runs": [],
    }
    fresh = references()
    for path in paths:
        rows = list(map(json.loads, path.read_text().splitlines()))
        stats = path.with_suffix(".stats")
        guard = json.loads(stats.read_text()) if stats.exists() else None
        if not rows:
            if not guard or not guard["exit"]:
                raise ValueError("Missing trial")
            out["runs"].append(
                {
                    "guard": guard,
                    "n": 0,
                    "backend": {
                        "devgem": "gem12",
                        "devmetal": "oss-metal",
                        "devmix": "mix",
                    }.get(path.stem, "unidentified"),
                }
            )
            continue
        split = "fresh" if rows[0]["case"] in fresh else "development"
        if split == "fresh" and list(fresh) != [r["case"] for r in rows]:
            raise ValueError("Incomplete fresh split")
        hybrid = any(r["backend"] == "local" for r in rows)
        for backend, mode in sorted(
            {(r["backend"], r["mode"]) for r in rows if r["backend"] != "local"}
        ):
            part = [
                r
                for r in rows
                if (r["backend"], r["mode"]) == (backend, mode)
                or r["backend"] == "local"
            ]
            record = {
                "split": split,
                "backend": backend,
                "prompt": mode,
                "replay_checks": hybrid,
                "guard": guard,
            }
            record.update(subset(part, fresh if split == "fresh" else GOLD | MODE_KEYS))
            out["runs"].append(record)
    return out


if __name__ == "__main__":
    print(
        json.dumps(report([Path(p) for p in sys.argv[1:]]), allow_nan=False, indent=1)
    )
