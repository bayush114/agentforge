"""Cross-check valid Python expressions outside the bounded AST interpreter subset."""

import argparse
import ast
import json
from pathlib import Path

from behavior import PY_CASES, fenced, run_tests


def check(answer):
    source, format_ok = fenced(answer.get("answer", ""), "python")
    if not source or not format_ok or answer.get("stop") != "complete":
        return ["missing", "missing"]
    tree = ast.parse(source)
    if not tree.body or not isinstance(tree.body[-1], ast.Expr):
        return ["no final expression", "no final expression"]
    last = tree.body.pop()
    body = ast.unparse(tree) + "\nreturn " + ast.unparse(last.value)
    submission = "def solution(balance, changes):\n" + "\n".join(
        "    " + line for line in body.splitlines()
    )
    outcomes = []
    for group in PY_CASES:
        harness = (
            "import unittest\nfrom solution import solution\n"
            "class Cases(unittest.TestCase):\n    def test_examples(self):\n"
            f"        for balance, changes, expected in {group!r}:\n"
            "            before = changes[:]\n"
            "            self.assertEqual(solution(balance, changes), expected)\n"
            "            self.assertEqual(changes, before)\n"
        )
        result = run_tests({"solution.py": submission, "verify.py": harness}, ["verify.py"])
        outcomes.append(result.status)
    return outcomes


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("receipt", type=Path)
    opts = parser.parse_args()
    answers = {row["id"]: row for row in map(json.loads, opts.receipt.read_text().splitlines())}
    print(json.dumps({"python_secondary_checks": check(answers.get("python", {}))}))
