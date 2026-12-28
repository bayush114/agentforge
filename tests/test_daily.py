import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from pilot import conversation, worker
from pilot.grounding import witness


class DailyPilot(unittest.TestCase):
    def test_followup_uses_user_anchor_only(self):
        req = {
            "daily_context": True,
            "reference_notes": True,
            "question": "Why wouldn't a longer wait inside that loop help?",
            "history": [
                [
                    "SQLite WAL worker hits SQLITE_BUSY_SNAPSHOT.",
                    "Fabricated PostgreSQL advice.",
                ]
            ],
        }
        source = {}
        messages, _ = worker.prepare(
            req, "Debug", lambda messages: messages, reference_lines=source
        )
        self.assertIn("sqlite-wal", source)
        self.assertNotIn("Fabricated", conversation.query(req))
        self.assertIn(
            "Fabricated", str(messages)
        )  # normal visible history, never retrieval authority
        new = req | {
            "question": "Explain cancellation of Python 3.13 asyncio TaskGroup siblings"
        }
        self.assertEqual(conversation.query(new), new["question"])
        source = {}
        worker.prepare(new, "Learn", lambda messages: messages, reference_lines=source)
        self.assertIn("py-task", source)
        self.assertNotIn("sqlite-wal", source)

    def test_named_platform_can_find_notes_from_related_source(self):
        req = {
            "question": "What causes Node.js to repeat a message under load?",
            "daily_context": True,
            "reference_notes": True,
            "repository": {
                "transport.ts": (
                    "import { once } from 'node:events';\n"
                    "export async function send(pipe, message) {\n"
                    "  if (!pipe.write(message)) await once(pipe, 'drain');\n"
                    "}\n"
                ),
            },
        }
        base = dict(req, repository={})
        for case, expected in (
            (req, True),
            (base, False),
            (
                dict(req, question=req["question"].replace("Node.js", "Node.js 22")),
                False,
            ),
            (dict(req, reference_notes=False), False),
            (
                dict(
                    req, repository={"notes.md": next(iter(req["repository"].values()))}
                ),
                False,
            ),
        ):
            with self.subTest(
                question=case["question"], files=list(case["repository"])
            ):
                source = {}
                worker.prepare(case, "Debug", lambda rows: rows, reference_lines=source)
                self.assertEqual("node-stream" in source, expected)

    def test_short_followups_still_recover_the_latest_concrete_topic(self):
        req = {
            "daily_context": True,
            "question": "Why?",
            "history": [
                ["PostgreSQL concurrent index migration", "old"],
                ["SQLite WAL read upgrade", "ignored assistant"],
                ["How about a retry?", "ignored assistant"],
            ],
        }
        words = conversation.query(req)
        self.assertIn("SQLite WAL read upgrade", words)
        self.assertNotIn("PostgreSQL", words)
        self.assertNotIn("ignored assistant", words)

    def test_repository_rejects_outside_sensitive_or_oversize_text(self):
        for files in (
            {"../outside.py": "print(1)"},
            {"vendor/pkg.py": "print(1)"},
            {"Stock.py": "pass", "stock.py": "pass"},
            {"data.py": "password = 'synthetic'"},
            {"file.py": "x" * 24577},
            {"config.json": "{}"},
        ):
            with self.subTest(files=list(files)), self.assertRaises(ValueError):
                conversation.files({"repository": files})

    def test_repository_excerpts_are_scoped_and_audited(self):
        files = {
            "worker.py": "from source import reserve\nreserve(db)\n",
            "source.py": "def reserve(db):\n    db.commit()\n",
            "catalog.sql": "CREATE INDEX seen ON event(event_id);\n",
        }
        req = {
            "question": "Trace reserve from worker.py and the catalog.sql index.",
            "repository": files,
            "daily_context": True,
        }
        shown = {}
        messages, _ = worker.prepare(
            req, "Debug", lambda messages: messages, repo_lines=shown
        )
        self.assertIn("source.py", shown)
        self.assertIn("plain non-unique", messages[-1]["content"])
        self.assertEqual(conversation.audit("See [source.py:1-2].", files, shown), "")
        self.assertIn(
            "outside",
            conversation.audit("[source.py:12] and [outside.py:1]", files, shown),
        )

    def test_explicit_current_example_only_even_with_history(self):
        base = {
            "question": "What does that mean?",
            "daily_context": True,
            "history": [["Earlier turn", "Verify example:\n```sql\nSELECT 22\n```"]],
            "repository": {"source.py": "x = 4"},
        }
        self.assertIsNone(witness(base))
        req = base | {
            "question": "Check my input.\nVerify example:\n```sql\nSELECT 6*7\n```"
        }
        self.assertEqual(witness(req).value, [[42]])
        self.assertIsNone(witness(req | {"daily_context": False}))
        self.assertIsNone(witness(req | {"document": "Separate attachment"}))

    def test_learning_is_an_explicit_presentation_mode(self):
        guided, _ = worker.prepare(
            {"question": "Explain a lease", "learning": "Guided"},
            "Learn",
            lambda messages: messages,
        )
        self.assertIn("step by step", guided[0]["content"])
        unknown, _ = worker.prepare(
            {"question": "Explain a lease", "learning": "Do something else"},
            "Learn",
            lambda messages: messages,
        )
        self.assertNotIn("Do something else", unknown[0]["content"])

    def test_worker_keeps_receipts_separate_and_calls_model_once(self):
        loaded = []

        class Model:
            def __init__(self, key):
                loaded.append(key)

            def encode(self, messages):
                return messages

            def stream(self, _):
                yield "See [src.py:5].", "stop", 10

        req = {
            "question": "Review src.py. Verify how it works.\nVerify example:\n```sql\nSELECT 2\n```",
            "daily_context": True,
            "history": [["Prior", "Reply"]],
            "repository": {"src.py": "value=2\n"},
        }
        output = io.StringIO()
        with (
            patch.object(worker, "installed", return_value=["oss-native"]),
            patch.object(sys, "stdin", io.StringIO(json.dumps(req) + "\n")),
            redirect_stdout(output),
        ):
            worker.main(Model)
        events = list(map(json.loads, output.getvalue().splitlines()))
        self.assertEqual(loaded, ["oss-native"])
        self.assertTrue(any("repository_sources" in row for row in events))
        self.assertTrue(
            any("Result: [[2]]" in row.get("verification", "") for row in events)
        )
        self.assertTrue(events[-1]["citations"])
