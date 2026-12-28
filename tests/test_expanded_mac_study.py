"""Check the model channel boundaries and the held-out fixture runner."""

import io
import runpy
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

STUDY = Path(__file__).resolve().parents[1] / "benchmarks/expanded-mac"
TRIAL = runpy.run_path(str(STUDY / "trial_worker.py"))
BEHAVIOR = runpy.run_path(str(STUDY / "behavior.py"))

TOOL = runpy.run_path(str(STUDY / "tool_probe.py"))
RUN = runpy.run_path(str(STUDY / "run.py"))


class ExpandedStudy(unittest.TestCase):
    def test_screen_without_visible_answer_fails(self):
        batch = RUN["run_batch"]
        worker = MagicMock()
        worker.stdout = io.StringIO('{"done": true, "count": 3, "limit": false}\n')
        worker.__enter__.return_value = worker
        with (
            patch.dict(batch.__globals__, memory=lambda: (1, 0)),
            patch.object(batch.__globals__["subprocess"], "Popen", return_value=worker),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
            self.assertRaisesRegex(SystemExit, "Incomplete screen"),
        ):
            batch(Path("/tmp/study.app"), [{"id": "screen"}], True, require_complete=True)

    def test_aider_reports_only_visible_model_text(self):
        visible = TOOL["aider_visible"]
        self.assertEqual(visible("► **THINKING**\nprivate\n► **ANSWER**\nresult"), "result")
        self.assertEqual(visible("status\n<think>private"), "status")
        self.assertEqual(visible("► **THINKING**\nprivate"), "")

    def test_inkling_preserves_jinja_body_and_whitespace_controls(self):
        normalize = TRIAL["inkling_template"]
        self.assertEqual(
            normalize("{%- generation -%}{{- text -}}{%- endgeneration -%}"),
            "{%- if true -%}{{- text -}}{%- endif -%}",
        )

    def test_hidden_text_is_dropped_until_documented_gguf_channel_marker(self):
        qwen = TRIAL["TextChannel"]("qwen38", "<think>")
        inkling = TRIAL["TextChannel"]("inkling", "<|message_model|>")
        self.assertEqual(
            "".join(qwen.accept(s) for s in ["private", "</think>", "answer"]),
            "answer",
        )
        self.assertEqual(
            "".join(
                inkling.accept(s)
                for s in [
                    "<|content_thinking|>",
                    "private",
                    "<|end_message|>",
                    "<|message_model|>",
                    "<|content_text|>",
                    "answer",
                ]
            ),
            "answer",
        )

    def test_litert_exports_only_typed_assistant_text(self):
        visible = TRIAL["lite_visible"]
        part = {"type": "text", "text": "answer"}
        self.assertEqual(
            visible(
                {
                    "role": "assistant",
                    "content": [part],
                    "channels": {"analysis": "private"},
                }
            ),
            "answer",
        )
        self.assertEqual(visible({"role": "tool", "content": [part]}), "")

    def test_sql_fixture_rejects_null_collapsing_not_in(self):
        tenants, events, expected = BEHAVIOR["SQL_FIXTURES"][0]
        evaluate = BEHAVIOR["sql_result"]
        wrong = "SELECT id FROM tenants WHERE id NOT IN (SELECT tenant_id FROM events WHERE state='failed') ORDER BY id"
        right = "SELECT t.id FROM tenants t WHERE NOT EXISTS (SELECT 1 FROM events e WHERE e.tenant_id = t.id AND e.state='failed') ORDER BY t.id"
        self.assertNotEqual(evaluate(wrong, tenants, events), expected)
        self.assertEqual(evaluate(right, tenants, events), expected)
