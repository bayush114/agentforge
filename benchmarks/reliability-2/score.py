"""Independent oracles. Never imported by a predictor. No text execution."""

import json
import math
import statistics
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def references():
    # Separate calculations, not the assistant's evaluators.
    gold = {}
    lines = [(4, 7), (4, 5), (8, 9), (12, 11)]
    amounts = {4: [1, 3], 8: [2]}
    gold["S1"] = [
        [
            k,
            sum(price for src, price in lines if k == src) * len(amounts.get(k, [0])),
            sum(amounts.get(k, [0])) * sum(src == k for src, _ in lines),
        ]
        for k in sorted({x for x, _ in lines})
    ]
    last = {"a": 0, "b": 0}
    gold["S2"] = []
    for seq, k, n in sorted(
        [(3, "b", 4), (2, "a", 9), (1, "a", 5), (1, "b", 8), (4, "a", 2)]
    ):
        gold["S2"].append([k, seq, n - last[k]])
        last[k] = n
    delays = [1, 4, 11, 17, 17, 17]
    total = max(sum(delays[:i]) for i in range(7) if sum(delays[:i]) <= 32)
    gold["P1"] = [next(i for i in range(7) if sum(delays[:i]) == total), total]
    parcels = [
        math.ceil(n / s)
        for n, s in [(13, 4), (28, 6), (1, 7), (10, 5), (13, 2)]
        if n > s
    ]
    gold["P2"] = [sum(parcels), max(parcels), len(parcels)]
    gold["A1"] = math.ceil(8193 * 65537 / 4096) * 4096 * 3 + 1048576
    gold["A2"] = str(Fraction(875 * 64, 100000))
    # Verify by enumerating serial orders satisfying all conflicts, no graph library.
    from itertools import permutations

    for key, edges in [
        ("C1", [(1, 2), (2, 3), (3, 1)]),
        ("C2", [(4, 3), (4, 2), (3, 1), (2, 1)]),
    ]:
        nodes = {x for e in edges for x in e}
        gold[key] = any(
            all(p.index(a) < p.index(b) for a, b in edges) for p in permutations(nodes)
        )
    gold["N1"] = list(range(42, 44))
    rows = [(4, 7), (8, 2), (8, 5), (8, 9), (10, 6), (11, 1)]
    gold["N2"] = [[i for rev, i in rows[2:] if rev <= 8], [i for _, i in rows[2:4]]]
    ts = [71 + 1, 71, 73, 72]
    gold["N3"] = [
        ts[-1],
        max(ts),
        sum(x < max([70] + ts[:i]) for i, x in enumerate(ts)),
    ]
    ends = [3 + max(4 + scan, 7 + 2) + 5 for scan in [6, 4]]
    gold["N4"] = ends + [ends[0] - ends[1]]
    starts = [0, 100, 215, 360]
    fits = [t for t in starts if t + 85 <= 300]
    gold["N5"] = [len(fits), fits[-1], fits[-1] + 85]
    joined = [80, 80, 80, 80, 120, 120]
    gold["N6"] = [sum(joined), sum(set(joined)), 80 + 80 + 120]
    gold["N7"] = [60, 12, 18]
    gold["N8"] = ["09:23", "unknown"]
    gold["N9"] = [1, 3 + 2, False]
    good = 180 + 35
    gold["N10"] = [good, 280 - good, round(100 * good / 280)]
    gold["N11"] = [len({"X7", "Y7", "X8"}), 3, 2]
    conf = (
        {"batch": 30, "fast": True, "ttl": 10}
        | {"batch": 18, "ttl": 15}
        | {"fast": False, "batch": 0}
    )
    gold["N12"] = list(conf.values())
    return gold


def grade(text, expected):
    first = (text.strip().splitlines() or [""])[0].strip()
    formatted = first.startswith("Result:")
    raw = first.removeprefix("Result:").strip()
    try:
        actual = json.loads(raw)
    except (ValueError, RecursionError):
        return False, False
    return json.dumps(actual, sort_keys=True) == json.dumps(
        expected, sort_keys=True
    ), formatted


def score(path):
    rows = (
        json.loads(path.read_text())
        if path.suffix == ".json"
        else list(map(json.loads, path.read_text().splitlines()))
    )
    gold = references()
    assert len(rows) == len(gold) and {r["case"] for r in rows} == set(gold)
    passed = []
    format_ok = 0
    for r in rows:
        correct, formatted = grade(r["answer"], gold[r["case"]])
        if correct and r.get("stop") not in ("timeout", "length"):
            passed.append(r["case"])
        format_ok += formatted
    print(
        path.name,
        len(passed),
        sum(k.startswith("N") for k in passed),
        format_ok,
        passed,
    )
    if "wall_s" in rows[0]:
        print(
            "median",
            statistics.median(r["wall_s"] for r in rows),
            "total",
            sum(r["wall_s"] for r in rows),
        )


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        score(Path(arg))
