"""Fast checks for the registered experiment without running a local model."""

import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/inkling-routing"
BEHAVIOR = runpy.run_path(str(ROOT / "behavior.py"))
STUDY = runpy.run_path(str(ROOT / "run.py"))
REVIEW = runpy.run_path(str(ROOT / "review.py"))


class RoutingStudy(unittest.TestCase):
    def test_development_cases_exclude_heldout_ids_and_strip_grading_tags(self):
        tuning = STUDY["tuning_cases"]()
        heldout = STUDY["heldout_cases"]()
        self.assertEqual(len(tuning), 4)
        self.assertEqual(len(heldout), 14)
        self.assertTrue(all("tier" not in row for row in heldout))
        self.assertTrue(all("question" in row for row in tuning + heldout))
        self.assertTrue(set(row["question"] for row in tuning).isdisjoint(
            row["question"] for row in heldout
        ))

    def test_bounded_python_rejects_replacement_input(self):
        reference = """rejected = 0
for amount in changes:
    proposed = balance + amount
    if proposed < 0:
        rejected += 1
    else:
        balance = proposed
(balance, rejected)"""
        row = {"answer": "```python\n" + reference + "\n```", "stop": "complete"}
        check = BEHAVIOR["evaluate"]
        self.assertEqual(check(row, "python")["checks"], [True, True])
        row["answer"] = row["answer"].replace("rejected = 0", "changes = []\nrejected = 0")
        self.assertEqual(check(row, "python")["checks"], [False, False])

    def test_sql_checks_latest_before_state_and_sort_order(self):
        reference = """SELECT j.id FROM jobs j JOIN
(SELECT job_id, state, ROW_NUMBER() OVER
 (PARTITION BY job_id ORDER BY seq DESC, event_id DESC) AS rank_number FROM events) e
ON e.job_id = j.id WHERE e.rank_number = 1 AND e.state = 'done' ORDER BY j.id"""
        self.assertEqual(BEHAVIOR["sql_check"](reference), [True, True])
        self.assertNotEqual(
            BEHAVIOR["sql_check"](reference.replace("event_id DESC", "event_id ASC")),
            [True, True],
        )

    def test_gate_requires_coverage_performance_and_no_swap(self):
        baseline = {"turns": 14, "pressure_after_unload": 1, "peak_swap_increase_mib": 0,
                    "difficult": 12, "difficult_possible": 22, "behavior": 8,
                    "coding_format": 4, "evidence": 2, "followup": 3,
                    "unsupported": 1, "warm_median_seconds": 7}
        original = {**baseline, "warm_median_seconds": 64}
        good = {**baseline, "difficult": 16, "warm_median_seconds": 44}
        gates = REVIEW["gates"]
        self.assertTrue(gates(baseline, original, good)["meets_latency"])
        self.assertTrue(gates(baseline, original, good)["meets_difficult_gain"])
        bad = {**good, "turns": 13, "warm_median_seconds": 47, "evidence": 1}
        result = gates(baseline, original, bad)
        self.assertFalse(result["complete_and_resource_safe"])
        self.assertFalse(result["meets_latency"])
        self.assertFalse(result["preserves_protected_measures"])
        baseline["protected_checks"] = {"java": [True, False]}
        good["protected_checks"] = {"java": [False, True]}
        self.assertFalse(gates(baseline, original, good)["preserves_protected_measures"])
