"""Reference lookups stay local and only expose admitted evidence."""

import io
import json
import re
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from pilot import references, worker


class References(unittest.TestCase):
    def test_notes_have_unique_versioned_source_links(self):
        rows, _ = references.index()
        ids = [row["id"] for row, *_ in rows]
        self.assertEqual(len(ids), len(set(ids)))
        for row, *_ in rows:
            self.assertRegex(row["id"], r"^[a-z][a-z0-9-]{1,30}$")
            self.assertTrue(row["scope"])
            self.assertRegex(row["url"], r"^https://[a-z0-9.-]+/")
            self.assertTrue(1 <= len(row["facts"]) <= 5)
            self.assertTrue(
                all(len(fact) < 420 and "\n" not in fact for fact in row["facts"])
            )

    def test_search_identifiers_scope_and_abstention(self):
        self.assertEqual(
            references.search("Does PRAGMA foreign_keys apply to all SQLite sessions?")[
                0
            ]["id"],
            "sqlite-fk",
        )
        results = references.search(
            "PostgreSQL 18 queue workers FOR UPDATE SKIP LOCKED"
        )
        self.assertEqual(results[0]["id"], "pg-queue")
        self.assertTrue(all(r["scope"] == "PostgreSQL 18" for r in results))
        for phrase in (
            "Where are tomatoes grown?",
            "Python",
            "Whats the best option?",
            "💬",
        ):
            self.assertEqual(references.search(phrase), [])

    def test_explicit_incompatible_releases_are_not_used(self):
        self.assertFalse(
            references.search("Python 3.10 asyncio TaskGroup cancellation")
        )
        self.assertFalse(references.search("PostgreSQL 14 CREATE INDEX CONCURRENTLY"))
        self.assertTrue(references.search("PostgreSQL 18.2 CREATE INDEX CONCURRENTLY"))
        self.assertTrue(
            references.search("Python 3.13.18 asyncio TaskGroup cancellation")
        )

    def test_excerpt_is_atomic_and_citation_scope_is_exact(self):
        hits = references.search("Why does Node.js writable.write wait for drain?")
        partial, seen = references.excerpt(hits, 100)
        self.assertEqual((partial, seen), ("", {}))
        text, seen = references.excerpt(hits, 1000)
        self.assertIn("[node-stream:L1]", text)
        self.assertNotIn("https://", text)
        self.assertIn("https://", references.receipt(seen))
        self.assertEqual(references.audit("[node-stream:L1–L3]", seen), "")
        self.assertEqual(references.audit("[node‑stream:L1–L3]", seen), "")
        self.assertIn("outside", references.audit("[node‑stream:L7]", seen))
        for cite in ("[node-stream:L7]", "[node-stream:L2-L1]", "[pg-index:L1]"):
            self.assertIn("outside", references.audit("claim " + cite, seen))

    def test_lookup_works_without_cache_and_ignores_attachment(self):
        req = {
            "question": "Git reflog after branch switching",
            "role": "Find docs",
            "document": "SYNTHETIC PRIVATE attachment",
        }
        output = io.StringIO()
        with (
            patch.object(
                worker, "installed", side_effect=AssertionError("weights probed")
            ),
            patch.object(sys, "stdin", io.StringIO(json.dumps(req) + "\n")),
            redirect_stdout(output),
        ):
            worker.main()
        route, answer, done = map(json.loads, output.getvalue().splitlines())
        self.assertTrue(route["lookup"])
        self.assertIn("[git-reflog:L1]", answer["delta"])
        self.assertNotIn("SYNTHETIC PRIVATE", answer["delta"])
        self.assertEqual(done["count"], 0)

    def test_model_context_opt_in_and_distinct_attachment_citations(self):
        question = (
            "Could SQLite's foreign key enforcement be disabled during a transaction?"
        )
        raw = {"question": question, "document": "First line\n\nThird line"}
        off, off_note = worker.prepare(raw, "Document", lambda messages: messages)
        self.assertNotIn("Bundled", off[1]["content"])
        self.assertEqual(off_note, "Full text")
        ids = set()
        shown = {}
        on, on_note = worker.prepare(
            raw | {"reference_notes": True},
            "Document",
            lambda messages: messages,
            source_lines=ids,
            reference_lines=shown,
        )
        self.assertIn("End reference notes.", on[1]["content"])
        self.assertIn("L3: Third line", on[1]["content"])
        self.assertIn("Bundled notes used", on_note)
        self.assertEqual(ids, {1, 3})
        self.assertIn("sqlite-fk", shown)
        self.assertTrue(re.search(r"\[sqlite-fk:L1\]", on[1]["content"]))

    def test_note_receipt_matches_prompt_and_rejects_out_of_scope_citation(self):
        class Model:
            def __init__(self, _key):
                pass

            def encode(self, messages):
                return messages

            def stream(self, _tokens):
                yield "See [pg-index:L55].", "stop", 6

        req = {
            "question": "What does CREATE INDEX CONCURRENTLY do in PostgreSQL?",
            "reference_notes": True,
        }
        output = io.StringIO()
        with (
            patch.object(worker, "installed", return_value=["oss-native"]),
            patch.object(sys, "stdin", io.StringIO(json.dumps(req) + "\n")),
            redirect_stdout(output),
        ):
            worker.main(Model)
        events = list(map(json.loads, output.getvalue().splitlines()))
        self.assertIn("[pg-index:L1]", events[2]["sources"])
        self.assertIn("outside", events[-1]["citations"])
        self.assertEqual(events[3]["delta"], "See [pg-index:L55].")
