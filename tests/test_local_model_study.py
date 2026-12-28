"""Regression checks for the local-only benchmark's answer handling."""

import runpy
import unittest
from pathlib import Path

STUDY = Path(__file__).resolve().parents[1] / "benchmarks/local-models"
FinalChannel = runpy.run_path(str(STUDY / "glimmer_worker.py"))["FinalChannel"]
VERIFY = runpy.run_path(str(STUDY / "verify.py"))


class LocalStudy(unittest.TestCase):
    def test_only_a_user_segment_is_visible(self):
        channel = FinalChannel("assistant")
        chunks = [
            " to=",
            "self",
            "<|message|>",
            "internal content",
            "<|eom|>",
            "<|start|>",
            "assistant",
            " to=commentary",
            "<|message|>",
            "update",
            "<|eom|>",
            "<|start|>",
            "assistant",
            " to=",
            "user",
            "<|message|>",
            "Visible",
            "<|eot|>",
            "ignored",
        ]
        self.assertEqual("".join(map(channel.accept, chunks)), "Visible")

    def test_missing_recipient_fails_closed(self):
        channel = FinalChannel("assistant to=self<|message|>")
        self.assertEqual(channel.accept("internal content"), "")
        self.assertEqual(channel.accept("<|message|>"), "")
        self.assertEqual(channel.accept("still internal"), "")

    def test_hidden_sql_rejects_filtering_before_latest(self):
        wrong = (
            "SELECT job, MAX(seq) FROM attempts WHERE status = 'failed' "
            "GROUP BY job ORDER BY job"
        )
        correct = (
            "SELECT a.job, a.seq FROM attempts a WHERE a.status = 'failed' AND "
            "a.seq = (SELECT MAX(b.seq) FROM attempts b WHERE b.job = a.job) ORDER BY a.job"
        )
        rows, expected = VERIFY["SQL"][0]
        self.assertNotEqual(VERIFY["sql_result"](wrong, rows), expected)
        self.assertEqual(VERIFY["sql_result"](correct, rows), expected)
