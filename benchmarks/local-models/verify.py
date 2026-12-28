"""Check two coding outputs against fixed synthetic inputs without executing Python."""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pilot.checks import Trace, Unsupported, query

SQL = (
    (
        [
            ("alpha", 2, "done"),
            ("zulu", 3, "failed"),
            ("alpha", 1, "failed"),
            ("beta", 4, "failed"),
            ("beta", 1, "done"),
        ],
        [["beta", 4], ["zulu", 3]],
    ),
    (
        [
            ("echo", 8, "failed"),
            ("alfa", 1, "failed"),
            ("echo", 2, "failed"),
            ("none", 20, "done"),
        ],
        [["alfa", 1], ["echo", 8]],
    ),
)
PY = (
    [(2, [5, 3, 4, 3], 5), (0, [3, 1, 2, 2], 3)],
    [(7, [11, 8, 6], 8), (3, [], 3), (4, [6, 4, 2], 4)],
)


def blocks(answer, language):
    pattern = rf"```{language}[ \t]*\n(.*?)\n```"
    matches = list(re.finditer(pattern, answer, re.IGNORECASE | re.DOTALL))
    if len(matches) != 1:
        return None, False
    return matches[0].group(1).strip(), matches[0].group(0) == answer.strip()


def sql_result(source, rows):
    values = ", ".join(f"('{job}', {seq}, '{status}')" for job, seq, status in rows)
    if not re.match(r"(?i)^select\b", source):
        raise Unsupported()
    return query(
        f"WITH attempts(job, seq, status) AS (VALUES {values})\n{source}"
    ).value


def inspect(path):
    answers = {row["id"]: row for row in map(json.loads, path.read_text().splitlines())}
    for case, kind in (("query", "sql"), ("frontier", "python")):
        row = answers.get(case, {})
        source, format_ok = blocks(row.get("answer", ""), kind)
        check = []
        status = row.get("stop", "missing")
        if source and len(source) <= 3000 and status == "complete":
            try:
                if kind == "sql":
                    check = [
                        sql_result(source, rows) == expected for rows, expected in SQL
                    ]
                else:
                    for group in PY:
                        values = [
                            Trace(
                                f"cursor = {cursor}\nacks = {acks!r}\n{source}", False
                            )
                            .run()
                            .value
                            for cursor, acks, _ in group
                        ]
                        check.append(values == [expected for _, _, expected in group])
            except (
                ValueError,
                SyntaxError,
                TypeError,
                AttributeError,
                KeyError,
                OverflowError,
                RecursionError,
                IndexError,
                sqlite3.Error,
            ) as exc:
                status = type(exc).__name__
                check = []
        print(
            json.dumps(
                {
                    "id": case,
                    "format": format_ok,
                    "behavior_checks": check,
                    "status": status,
                }
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    inspect(parser.parse_args().results)
