"""Verify guard classification and benchmark fixture behavior without local models."""

import io
import json
import runpy
import unittest
from pathlib import Path
from queue import SimpleQueue
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "benchmarks/phase-diagnostics"
OBSERVE = runpy.run_path(str(STUDY / "observe.py"))
BEHAVIOR = runpy.run_path(str(STUDY / "behavior.py"))
BRIDGE = runpy.run_path(str(STUDY / "bridge.py"))


class PhaseDiagnostics(unittest.TestCase):
    def test_idle_limit_cannot_extend_deadline_and_throttle_stops(self):
        stopped = OBSERVE["stopped"]
        self.assertEqual(stopped(126, 0, 10, 420, True), "no progress")
        self.assertEqual(stopped(421, 0, 419, 420, True), "deadline")
        self.assertIsNone(stopped(419, 0, 418, 420, True))
        thermal = OBSERVE["acceptable_thermal_status"]
        self.assertTrue(thermal("Note: No thermal warning level has been recorded"))
        self.assertFalse(thermal("CPU_Speed_Limit = 80"))
        self.assertFalse(thermal("Thermal warning level: 2"))

    def test_token_counts_are_recorded_separately_from_visible_text(self):
        inbox = SimpleQueue()
        for event in (
            {"phase": "backend_start"},
            {"token_progress": 1},
            {"token_progress": 2},
            {"delta": "visible"},
            {"done": True, "count": 2, "limit": False},
        ):
            inbox.put(json.dumps(event))
        worker = MagicMock()
        worker.stdin = io.StringIO()
        result = OBSERVE["turn"](worker, inbox, {"id": "case"}, [], True, 0, True)
        self.assertEqual(result["stop"], "complete")
        self.assertEqual(result["observed_tokens"], 2)
        self.assertEqual(result["answer"], "visible")
        self.assertIn("backend_start", result["phases"])

    def test_source_instrumentation_is_pinned_and_restores_existing_limits(self):
        generate = BRIDGE["instrument"]
        base = (ROOT / "pilot/inference.cpp").read_text()
        after = generate(base)
        self.assertIn("cpu_experts ? 24 : 28", after)
        self.assertIn("cpu_experts ? 24 : 44", generate(base, 44))
        self.assertIn("n_threads = config.n_threads_batch = 4", after)
        self.assertIn('phase("prefill_start")', after)
        self.assertIn('phase("prefill_done")', after)
        with self.assertRaises(ValueError):
            generate(base.replace("llama_backend_init", "other_init"))

    def test_sql_requires_zero_rows_duplicates_names_and_order(self):
        sql = """SELECT b.id, COUNT(DISTINCT d.attempt_id) AS delivered_count
FROM batches b LEFT JOIN deliveries d ON d.batch_id = b.id AND d.outcome = 'delivered'
GROUP BY b.id ORDER BY b.id"""
        evaluate = BEHAVIOR["evaluate"]
        row = {"stop": "complete", "answer": f"```sql\n{sql}\n```"}
        self.assertEqual(evaluate(row, "sql")["checks"], [True, True])
        row["answer"] = row["answer"].replace("DISTINCT ", "")
        self.assertFalse(any(evaluate(row, "sql")["checks"]))

    def test_python_keeps_input_bound_and_requires_a_final_expression(self):
        good = """best = 0
run = 0
for sample in samples:
    if sample > 0:
        run += 1
        if run > best:
            best = run
    else:
        run = 0
best"""
        evaluate = BEHAVIOR["evaluate"]
        row = {"stop": "complete", "answer": f"```python\n{good}\n```"}
        self.assertEqual(evaluate(row, "python")["checks"], [True, True])
        row["answer"] = row["answer"].replace("best = 0", "samples = [1]\nbest = 0")
        self.assertEqual(evaluate(row, "python")["status"], "Unsupported")
