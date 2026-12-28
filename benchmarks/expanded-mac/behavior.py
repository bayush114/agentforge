"""Run only bounded synthetic SQL and restricted Python behavior checks."""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pilot.checks import Trace, Unsupported, query

SQL_FIXTURES = (
    (
        [1, 2, 3, 4],
        [(None, "failed"), (1, "done"), (2, "failed"), (3, "retry")],
        [[1], [3], [4]],
    ),
    (
        [9, 7, 8],
        [(9, "failed"), (9, "failed"), (8, "done"), (8, "retry")],
        [[7], [8]],
    ),
)
CODE_FIXTURES = (
    [([4, 1, 4, -1, 2, 0, 2], 3), ([3, 3, 3, 1], 2)],
    [([], 0), ([-2, 0, 0], 0), ([4], 1)],
)


def sql_result(source, tenants, events):
    if not re.match(r"(?i)^select\b", source):
        raise Unsupported()
    tenant_rows = ",".join(f"({value})" for value in tenants)
    event_rows = ",".join(
        f"({value if value is not None else 'NULL'}, '{state}')"
        for value, state in events
    )
    return query(
        f"WITH tenants(id) AS (VALUES {tenant_rows}),"
        f" events(tenant_id,state) AS (VALUES {event_rows})\n{source}"
    ).value


def evaluate(row, kind):
    answer = row.get("answer", "")
    pattern = rf"```{kind}[ \t]*\n(.*?)\n```"
    blocks = list(re.finditer(pattern, answer, re.IGNORECASE | re.DOTALL))
    status = row.get("stop", "missing")
    checks = []
    format_ok = len(blocks) == 1 and blocks[0].group(0) == answer.strip()
    if status == "complete" and len(blocks) == 1 and len(blocks[0].group(1)) <= 2500:
        source = blocks[0].group(1).strip()
        try:
            if kind == "sql":
                checks = [
                    sql_result(source, tenants, events) == expected
                    for tenants, events, expected in SQL_FIXTURES
                ]
            else:
                checks = [
                    [
                        Trace(f"attempts = {attempts!r}\n{source}", False).run().value
                        for attempts, _ in cases
                    ]
                    == [expected for _, expected in cases]
                    for cases in CODE_FIXTURES
                ]
        except (
            SyntaxError,
            ValueError,
            TypeError,
            OverflowError,
            KeyError,
            IndexError,
            RecursionError,
            sqlite3.Error,
        ) as exc:
            status = type(exc).__name__
    return {"format": format_ok, "checks": checks, "status": status}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("answers", type=Path)
    options = parser.parse_args()
    rows = {
        row["id"]: row
        for row in map(json.loads, options.answers.read_text().splitlines())
    }
    for name, language in (("sql", "sql"), ("code", "python")):
        print(json.dumps({"id": name, **evaluate(rows.get(name, {}), language)}))
