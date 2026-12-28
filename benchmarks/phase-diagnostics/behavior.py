"""Run SQLite and bounded Python against held-out, fixed synthetic inputs."""

import argparse
import ast
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pilot.checks import Trace, Unsupported, query

SQL_CASES = (
    ([3, 1, 2, 4], [(1, 50, "delivered"), (1, 50, "delivered"), (1, 61, "retry"),
                     (2, None, "delivered"), (None, 98, "delivered"), (99, 91, "delivered")],
     [[1, 1], [2, 0], [3, 0], [4, 0]]),
    ([90, 70], [(90, 4, "failed"), (90, 4, "delivered"), (90, 5, "delivered"),
                (70, 4, "delivered"), (70, 4, "delivered"), (70, 8, None)],
     [[70, 1], [90, 2]]),
)
PYTHON_CASES = (
    [([2, 3, 0, 7, -1, 9, 7, 4, 0, 1], 3), ([1, 0, 2, 0, 3, 0], 1)],
    [([], 0), ([-2, 0], 0), ([2], 1), ([4, 1, 6, 2], 4)],
)


def sql_result(source, batches, deliveries):
    if not re.match(r"(?i)^select\b", source):
        raise Unsupported()
    batch_values = ",".join(f"({item})" for item in batches)
    values = ",".join(
        "(" + ",".join(
            "NULL" if value is None else f"'{value}'" if isinstance(value, str) else str(value)
            for value in row
        ) + ")"
        for row in deliveries
    )
    result = query(
        f"WITH batches(id) AS (VALUES {batch_values}),"
        f" deliveries(batch_id,attempt_id,outcome) AS (VALUES {values})\n{source}"
    )
    if not re.match(r"\d+ row\(s\) · id, delivered_count\.", result.detail):
        raise Unsupported()
    return result.value


def snippet(source):
    tree = ast.parse(source)
    if any(
        isinstance(node, ast.Call)
        or (isinstance(node, ast.Name) and node.id == "samples" and isinstance(node.ctx, ast.Store))
        for node in ast.walk(tree)
    ):
        raise Unsupported()
    return source


def evaluate(row, kind):
    answer = row.get("answer", "").strip()
    blocks = list(re.finditer(rf"```{kind}[ \t]*\n(.*?)\n```", answer, re.IGNORECASE | re.DOTALL))
    format_ok = len(blocks) == 1 and blocks[0][0] == answer
    status = row.get("stop", "missing")
    scores = []
    if status == "complete" and len(blocks) == 1 and len(blocks[0][1]) <= 2500:
        source = blocks[0][1].strip()
        try:
            if kind == "sql":
                scores = [
                    sql_result(source, batches, deliveries) == expected
                    for batches, deliveries, expected in SQL_CASES
                ]
            else:
                source = snippet(source)
                scores = [
                    all(Trace(f"samples = {data!r}\n{source}", False).run().value == expected
                        for data, expected in cases)
                    for cases in PYTHON_CASES
                ]
        except (ValueError, SyntaxError, TypeError, KeyError, IndexError, RecursionError,
                OverflowError, sqlite3.Error) as exc:
            status = type(exc).__name__
    return {"format": format_ok, "checks": scores, "status": status}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("answers", type=Path)
    opts = cli.parse_args()
    rows = {r["id"]: r for r in map(json.loads, opts.answers.read_text().splitlines())}
    for name, kind in (("sql", "sql"), ("code", "python")):
        print(json.dumps({"id": name, **evaluate(rows.get(name, {}), kind)}))


if __name__ == "__main__":
    main()
