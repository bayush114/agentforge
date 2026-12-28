"""Benchmark acceptance must distinguish valid outputs from plausible wrong code."""

import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "score_deep", Path(__file__).resolve().parents[1] / "benchmarks/deep-routing/score.py"
)
score = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(score)


class Behavior(unittest.TestCase):
    def setUp(self):
        self.correct = (
            "previous = None\ncount = 0\nfor reading in readings:\n"
            "    if previous is not None:\n        if reading < previous:\n"
            "            count += 1\n    previous = reading\ncount"
        )

    def block(self, source, language):
        return f"```{language}\n{source}\n```"

    def test_python_checks_identity_and_rejects_answer_that_counts_increases(self):
        self.assertEqual(score.python_checks(self.block(self.correct, "python")), [1, 1])
        wrong = self.correct.replace("< previous", "> previous")
        self.assertEqual(score.python_checks(self.block(wrong, "python")), [0, 0])
        forbidden = "readings = []\n" + self.correct
        self.assertEqual(score.python_checks(self.block(forbidden, "python")), [0, 0])

    def test_sql_checks_zero_rows_sorting_and_declared_column(self):
        select = (
            "SELECT c.id, count(v.customer_id) AS visit_count FROM customers c "
            "LEFT JOIN visits v ON c.id = v.customer_id AND v.intent = 'support' "
            "GROUP BY c.id ORDER BY c.id"
        )
        self.assertEqual(score.sql_checks(self.block(select, "sql")), [1, 1])
        wrong = select.replace("LEFT JOIN", "JOIN")
        self.assertEqual(score.sql_checks(self.block(wrong, "sql")), [0, 0])
        mutated = select.replace("SELECT", "DELETE", 1)
        self.assertEqual(score.sql_checks(self.block(mutated, "sql")), [0, 0])
