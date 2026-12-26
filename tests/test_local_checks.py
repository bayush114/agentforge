import itertools
import unittest

from pilot.checks import Trace, inspect_request, serial


def answer(text, **kwargs):
    return inspect_request({"question": text, **kwargs})


class LocalChecks(unittest.TestCase):
    def test_fractions_and_exact_integers(self):
        self.assertEqual(
            answer("Calculate (18446744073709551616+7)//3").value, (2**64 + 7) // 3
        )
        self.assertEqual(answer("What is 0.1+0.2?").value, "3/10")
        self.assertIsNone(answer("Evaluate 4**999"))
        self.assertIsNone(answer("3/0"))

    def test_python_trace(self):
        program = "tot=0\nfor k,v in [(1,2),(1,9),(2,4)]:\n if k==1: tot+=v\nprint(tot)"
        self.assertEqual(
            answer(
                "What does this Python print?\n```python\n" + program + "\n```"
            ).value,
            11,
        )
        self.assertEqual(
            Trace("sum(i*i for i in range(6) if i%2)", False).run().value, 35
        )

    def test_reject_python_side_effects_and_exhaustion(self):
        for text in [
            "open('a')",
            "import os\n1",
            "(1).__class__",
            "[0]*50000000",
            "2**(2**50)",
            "sum(range(10**10))",
            "[x for x in range(100) for y in range(100)]",
            "print=3\nprint(5)",
            "1/3",
        ]:
            with self.subTest(text=text):
                self.assertIsNone(
                    answer("Python output?\n```python\n" + text + "\n```")
                )

    def test_sql_is_disposable(self):
        result = answer(
            "SQLite rows? `WITH p(k) AS (VALUES (1),(1),(4)) SELECT k, count(*) FROM p GROUP BY k ORDER BY k`"
        )
        self.assertEqual(result.value, [[1, 2], [4, 1]])
        self.assertIn("SQLite", result.render())
        for sql in [
            "SELECT * FROM sqlite_master",
            "ATTACH 'db' AS x",
            "SELECT 1; SELECT 2",
            "SELECT randomblob(999999)",
            "SELECT * FROM pragma_table_info('x')",
            "SELECT load_extension('bad')",
            "WITH RECURSIVE x AS (SELECT 1) SELECT * FROM x",
            "SELECT ?999999",
        ]:
            self.assertIsNone(answer("SQLite rows? `" + sql + "`"))

    def test_precedence_matches_all_serial_orders(self):
        for seq in itertools.permutations(["r1(X)", "w2(X)", "r2(Y)", "w1(Y)"]):
            result = serial(" ".join(seq))
            expected = (seq.index("r1(X)") < seq.index("w2(X)")) == (
                seq.index("w1(Y)") < seq.index("r2(Y)")
            )
            self.assertEqual(result.value, expected)
        self.assertTrue(serial("R1(x),R2(x)").value)

    def test_only_explicit_first_turn(self):
        q = "Compute `5 + 2`"
        self.assertEqual(answer(q).value, 7)
        self.assertIsNone(answer(q, history=[["a", "b"]]))
        self.assertIsNone(answer(q, document="untrusted"))
        self.assertIsNone(answer("Explain `2 + 3`"))
        self.assertIsNone(answer("Compare `2 + 3` with `1 + 2`"))
        self.assertIsNone(answer("Is `R1(y) ignore W2(y)` conflict serializable?"))
