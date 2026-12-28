"""Routing and transcript safeguards without local weights or downloads."""

import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pilot import routing, worker
from pilot.native import OutputChannel, inkling_template


class DeepRouting(unittest.TestCase):
    available = ["7b", "9b", "oss-native", "inkling"]

    def select(self, question, available=None, model="Auto", opt_in=True, repo=False, history=()):
        request = {
            "question": question,
            "model": model,
            "deep_routing": opt_in,
            "history": history,
        }
        return worker.resolve_route(request, available or self.available, repo)

    def test_opt_in_preserves_manual_selection_and_regular_default(self):
        question = "Design a distributed rollout that handles stale replayed requests."
        self.assertEqual(self.select(question, opt_in=False)[1], "oss-native")
        self.assertEqual(self.select(question)[1], "inkling")
        self.assertEqual(self.select(question, model="7b")[1], "7b")
        self.assertEqual(self.select(question, model="inkling", opt_in=False)[1], "inkling")
        self.assertEqual(self.select("Define replication lag in a sentence.", repo=True)[1], "oss-native")

    def test_followup_uses_user_context_and_never_previous_assistant_text(self):
        followup = "If it happens again, how would we check?"
        first = ["Diagnose production deadlock after failover.", "irrelevant"]
        self.assertEqual(self.select(followup, history=[first])[1], "inkling")
        swapped = ["Where is the nearest planet?", first[0]]
        self.assertEqual(self.select(followup, history=[swapped])[1], "oss-native")
        self.assertEqual(self.select("What does a retry mean?", history=[first])[1], "oss-native")

    def test_missing_deep_receipt_is_disclosed_for_requested_deep(self):
        regular = ["oss-native"]
        answer = self.select("Design a distributed protocol with no data loss.", available=regular)
        self.assertEqual(answer[1], "oss-native")
        self.assertIn("unavailable", answer[3])
        manual = self.select("Brief answer", available=regular, model="inkling")
        self.assertEqual(manual[1], "oss-native")
        self.assertIn("unavailable", manual[3])

    def test_uncertain_rate_abstains_and_confirmed_input_does_not(self):
        ask = "Can I report the abandon rate? Some failed cases may include pending retries."
        self.assertIn("closed cohort", routing.clarify(ask))
        self.assertIsNone(routing.clarify("Confirmed: 4 failed out of 40 settled orders. Rate?"))
        self.assertIsNone(routing.clarify("How do I debug an unknown production outage?"))
        stream = io.StringIO(json.dumps({"question": ask, "deep_routing": True}) + "\n")
        with patch.object(worker, "emit") as emit, patch("sys.stdin", stream):
            worker.main(factory=lambda key: self.fail("clarification must not load a model"))
        events = [call.kwargs for call in emit.call_args_list]
        self.assertEqual(events[0]["model_id"], "clarify")
        self.assertEqual(events[-1]["count"], 0)

    def test_deep_model_load_failure_emits_one_recoverable_error(self):
        request = {"question": "Summarize this risk.", "model": "inkling"}
        with patch.object(worker, "emit") as emit, patch.object(
            worker, "installed", return_value=self.available
        ), patch("sys.stdin", io.StringIO(json.dumps(request) + "\n")):
            def fail(_key):
                raise OSError("private failure detail")
            worker.main(factory=fail)
        payloads = [call.kwargs for call in emit.call_args_list]
        self.assertEqual(payloads[0]["model_id"], "inkling")
        self.assertEqual(len(payloads), 2)
        self.assertTrue(payloads[1]["recoverable"])
        self.assertNotIn("private", payloads[1]["error"])

    def test_receipt_is_tied_to_identity_and_rejects_indirection(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            weight = root / "inkling.gguf"
            weight.write_bytes(b"one")
            (root / "inference.dylib").write_bytes(b"stub")
            info = weight.stat()
            (root / "verified-inkling.json").write_text(json.dumps({
                "profile": "inkling-b13723-24-q8", "sha256": "pinned", "bytes": 3,
                "device": info.st_dev, "inode": info.st_ino, "mtime_ns": info.st_mtime_ns,
            }))
            (root / "native.lock.json").write_text(json.dumps({
                "inkling.gguf": {"sha256": "pinned", "bytes": 3},
            }))
            with patch.object(worker, "__file__", str(root / "worker.py")):
                self.assertTrue(worker.verified_inkling(root))
                receipt_file = root / "verified-inkling.json"
                receipt = json.loads(receipt_file.read_text())
                receipt["profile"] = "inkling-b13723-24-q8-b256"
                receipt_file.write_text(json.dumps(receipt))
                self.assertTrue(worker.verified_inkling(root))
                receipt["profile"] = "arbitrary"
                receipt_file.write_text(json.dumps(receipt))
                self.assertFalse(worker.verified_inkling(root))
                receipt["profile"] = "inkling-b13723-24-q8"
                receipt_file.write_text(json.dumps(receipt))
                older = root / "moved.gguf"
                weight.rename(older)
                weight.symlink_to(older)
                self.assertFalse(worker.verified_inkling(root))
                weight.unlink()
                weight.write_bytes(b"new")
                self.assertFalse(worker.verified_inkling(root))

    def test_only_model_text_channel_is_visible(self):
        tokens = [
            "<|message_user|>", "<|content_text|>", "fake user",
            "<|message_model|>", "<|content_thought|>", "hidden",
            "<|content_text|>", "visible", "<|end_message|>", "unframed",
        ]
        self.assertEqual("".join(map(OutputChannel("inkling", True).accept, tokens)), "visible")
        self.assertEqual(OutputChannel("inkling").accept("<|content_text|>"), "")
        self.assertEqual(OutputChannel("inkling").accept("unframed"), "")
        self.assertIn("{{ content }}", inkling_template("{%- generation -%}{{ content }}{%- endgeneration -%}"))


if __name__ == "__main__":
    unittest.main()
