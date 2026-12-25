"""Opt-in Metal check. A seeded fault makes the retry path reproducible."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from agentforge.demo import TARGET, TASK, TESTS, fixture
from agentforge.engine import execute
from agentforge.model import LocalCoder


@unittest.skipUnless(os.getenv("AGENTFORGE_LIVE") == "1", "requires cached MLX weights")
class LocalRecovery(unittest.TestCase):
    def test_recover_from_injected_overcount(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            fixture(root)
            calls = []

            def predict(request):
                if not calls:
                    calls.append("injected")
                    return json.dumps(
                        {
                            "plan": "Inject a faulty partial batch calculation",
                            "old": "count // size",
                            "new": "count // size + 1",
                        }
                    )
                self.assertEqual(request["feedback"]["status"], "failed")
                self.assertIn("AssertionError", request["feedback"]["diagnostic"])
                calls.append("local")
                return LocalCoder()(request)

            # Only this hardcoded disposable fixture grants test and apply consent.
            status = execute(root, TASK, TARGET, TESTS, [], predict, lambda _: True)
            self.assertEqual(calls, ["injected", "local"])
            self.assertEqual(status, "applied")
