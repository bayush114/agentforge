"""Prepare blinded answer sheets and score separate behavior and timing receipts."""

import argparse
import ast
import json
import operator
import random
import re
import sqlite3
import statistics
import sys
from pathlib import Path

GROUNDED_CASES = frozenset({"extract", "lease-trace", "incident"})
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from pilot.checks import Trace, Unsupported, query


def read_rows(path):
    rows = [json.loads(line.removeprefix("ROUTE_ROW ")) for line in path.read_text().splitlines()
            if line.startswith("ROUTE_ROW ")]
    expected = list(json.loads((HERE / "rubric.json").read_text()))
    if [row["id"] for row in rows] != expected:
        raise ValueError("Missing, extra or out-of-order turns")
    return {row["id"]: row for row in rows}


def fenced(answer, language):
    block = re.fullmatch(r"\s*```" + language + r"\s*\n(.+?)\n```\s*", answer, re.DOTALL | re.IGNORECASE)
    if not block or len(block[1]) > 2200:
        raise Unsupported()
    return block[1].strip()


class EvaluationTrace(Trace):
    """Accept Python identity comparisons and slicing on safe interpreter values."""

    def expr(self, node):
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            operation = {ast.Is: operator.is_, ast.IsNot: operator.is_not}.get(type(node.ops[0]))
            if operation:
                self.tick()
                return operation(self.expr(node.left), self.expr(node.comparators[0]))
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            self.tick()
            value = self.expr(node.value)
            bounds = [self.expr(x) if x is not None else None
                      for x in (node.slice.lower, node.slice.upper, node.slice.step)]
            return self.bounded(value[slice(*bounds)])
        return super().expr(node)


def python_checks(answer):
    groups = ([[3, 3, -2, 6, 4, 4, -10], [-1, 6, -2, 10, 1]], [[], [5], [3, 2, 1], [2, 3, 3]])
    try:
        program = fenced(answer, "python")
        for node in ast.walk(ast.parse(program)):
            if isinstance(node, (ast.Call, ast.Import, ast.ImportFrom, ast.BoolOp)):
                raise Unsupported()
            if isinstance(node, ast.Name) and node.id == "readings" and not isinstance(node.ctx, ast.Load):
                raise Unsupported()
    except (Unsupported, SyntaxError):
        return [0, 0]

    def passes(readings):
        trace = EvaluationTrace(program, False)
        trace.env["readings"] = readings
        expected = sum(after < before for before, after in zip(readings, readings[1:]))
        try:
            result = trace.run().value
            return type(result) is int and result == expected
        except (Unsupported, ArithmeticError, LookupError, ValueError, TypeError, RecursionError):
            return False

    return [int(all(map(passes, values))) for values in groups]


def sql_checks(answer):
    groups = (
        ("(4),(9),(13)", "(4,'support'),(4,'support'),(4,'docs'),(9,'support')",
         [[4, 2], [9, 1], [13, 0]]),
        ("(93),(3),(2)", "(2,'support'),(44,'support'),(NULL,'support'),(3,'SUPPORT'),(93,NULL)",
         [[2, 1], [3, 0], [93, 0]]),
    )
    try:
        candidate = fenced(answer, "sql")
        if not re.match(r"(?i)^select\b", candidate):
            raise Unsupported()
    except Unsupported:
        return [0, 0]

    def passes(customers, visits, expected):
        template = f"WITH customers(id) AS (VALUES {customers}), visits(customer_id,intent) AS (VALUES {visits}) "
        try:
            result = query(template + candidate)
            return result.value == expected and " · id, visit_count." in result.detail
        except (Unsupported, sqlite3.Error):
            return False

    return [int(passes(*values)) for values in groups]


def observed_path(row):
    if row["role"] == "Local check":
        return "check"
    if row["role"] == "Clarification":
        return "clarify"
    if "Inkling" in row["model"]:
        return "deep"
    return "regular" if "GPT-OSS" in row["model"] else "unknown"


def stats(rows):
    groups = {}
    for row in rows.values():
        path = observed_path(row)
        if path in {"check", "clarify"}:
            lifecycle = "model-free"
        elif not row["prior_model"]:
            lifecycle = "cold"
        elif row["prior_pid"] == row["pid"] and row["pid"]:
            lifecycle = "warm"
        else:
            lifecycle = "switch"
        groups.setdefault((path, lifecycle), []).append(row)
    result = {}
    for key, bucket in groups.items():
        visible = [r["first_visible_s"] for r in bucket if r["first_visible_s"] is not None]
        result["/".join(key)] = {
            "turns": len(bucket),
            "median_elapsed_s": round(statistics.median(r["elapsed_s"] for r in bucket), 3),
            "median_first_visible_s": round(statistics.median(visible), 3) if visible else None,
            "peak_worker_rss_gib": round(max(r["peak_rss_bytes"] for r in bucket) / 2**30, 3),
            "peak_swap_growth_mib": round(max(r["peak_swap_growth_bytes"] for r in bucket) / 2**20, 3),
        }
    return result


def blind(baseline, route, out, key_file):
    sheet, key = {}, {}
    rng = random.Random(2607)
    for case in baseline:
        rows = [("baseline", baseline[case]), ("route", route[case])]
        rng.shuffle(rows)
        key[case] = {letter: arm for letter, (arm, _) in zip("AB", rows)}
        sheet[case] = {
            letter: {field: row[field] for field in ("answer", "evidence")}
            for letter, (_, row) in zip("AB", rows)
        }
    out.write_text(json.dumps(sheet, indent=2) + "\n")
    key_file.write_text(json.dumps(key, indent=2) + "\n")


def report(baseline, route, reviews, key):
    questions = {q["id"]: q for q in json.loads((HERE / "questions.json").read_text())}
    out = {}
    for name, rows in {"baseline": baseline, "route": route}.items():
        semantic, unsupported, behavior, grounded = {}, {}, {}, {}
        for case, row in rows.items():
            if case in {"python", "sql"}:
                bits = python_checks(row["answer"]) if case == "python" else sql_checks(row["answer"])
                behavior[case] = bits
                semantic[case], unsupported[case] = sum(bits), 0
            else:
                letter = next(k for k, v in key[case].items() if v == name)
                grade = reviews[case][letter]
                if len(grade["criteria"]) != 2 or not all(n in (0, 1) for n in grade["criteria"]):
                    raise ValueError("Each reviewed answer needs two binary rubric scores")
                semantic[case] = sum(grade["criteria"])
                unsupported[case] = grade["unsupported"]
                if case in GROUNDED_CASES:
                    grounded[case] = grade["grounded"]
        out[name] = {
            "total": sum(semantic.values()), "out_of": len(questions) * 2,
            "difficult": sum(semantic[k] for k, q in questions.items() if q.get("difficult")),
            "difficult_out_of": 2 * sum(bool(q.get("difficult")) for q in questions.values()),
            "unsupported_claims": sum(unsupported.values()),
            "per_case": semantic,
            "behavior": behavior,
            "source_grounding": grounded,
            "observed_route": {case: observed_path(row) for case, row in rows.items()},
            "incomplete": {case: row["notice"] for case, row in rows.items() if not row["complete"]},
            "memory_normal": all(row["memory_normal"] for row in rows.values()),
            "performance": stats(rows),
        }
    out["route_mismatches"] = {
        case: {"expected": q["path"], "observed": observed_path(route[case])}
        for case, q in questions.items() if q["path"] != observed_path(route[case])
    }
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("route", type=Path)
    parser.add_argument("key", type=Path)
    stage = parser.add_mutually_exclusive_group(required=True)
    stage.add_argument("--blind", type=Path)
    stage.add_argument("--reviews", type=Path)
    args = parser.parse_args()
    baseline, route = read_rows(args.baseline), read_rows(args.route)
    if args.blind:
        blind(baseline, route, args.blind, args.key)
    else:
        result = report(baseline, route, json.loads(args.reviews.read_text()), json.loads(args.key.read_text()))
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
