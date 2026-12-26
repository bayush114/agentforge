import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock

from agentforge import session, workspace
from agentforge.diagnostics import expression_hints
from agentforge.discovery import Catalog
from agentforge.engine import edits, execute, rejection_feedback
from agentforge.evidence import conflict_notes, guarded_updates, show_gaps, write_path
from agentforge.examples import initialize
from agentforge.runner import Result, run_tests


class WriteEvidence(unittest.TestCase):
    def test_follow_conflict_guard_without_splicing_unrelated_updates(self):
        source = {
            "store.py": """7: def add():
8:     db.insert(Widget).values(counter=0)
9:     stmt.on_conflict_do_nothing(index_elements=[Widget.sku])
10:     if stale:
11:         db.update({"hit_count": 1})
92: def delete():
93:     db.update({"flag": 0})
""",
            "README.md": "1: Overview of widgets\n",
        }
        projected, markers = write_path("Why did a duplicate change hit_count?", source)
        self.assertIn("10:     if stale:", projected["store.py"])
        self.assertIn("Widget.sku", markers[0])
        self.assertNotIn("delete", str(projected))
        self.assertNotIn("README.md", projected)
        self.assertIsNone(write_path("explain layout", source))
        self.assertIsNone(write_path("check duplicate rows", {"a.sql": "1: SELECT 1"}))

    def test_conflict_target_and_consumer_validation_both_survive(self):
        files = {
            "db.ts": "10: INSERT INTO things VALUES(?,?) ON CONFLICT(owner,ref) DO NOTHING\n",
            "queue.ts": "29: if (!result.every(valid)) throw Error();\n30: await confirmDelivery(ids);\n",
            "notes.md": "1: Documentation\n",
        }
        selected, points = write_path(
            "Plan idempotent confirmDelivery with notes.md", files
        )
        self.assertEqual(set(selected), set(files))
        self.assertIn("owner,ref", points[0])
        self.assertTrue(any("result.every" in p for p in points))
        for path, code in selected.items():
            self.assertTrue(set(code.splitlines()) <= set(files[path].splitlines()))

    def test_guard_summary_requires_a_complete_contiguous_mutation(self):
        lines = {
            "inventory.py": """13:     if missing and event:
14:         session.query(Item).filter(
15:             Item.id == key, Item.rev < event
16:         ).update({"rev": event}, synchronize_session=False)
"""
        }
        facts = list(guarded_updates(lines))
        self.assertEqual(len(facts), 1)
        self.assertIn("missing and event", facts[0])
        self.assertIn("Item.id == key AND Item.rev < event", facts[0])
        self.assertIn("'rev': event", facts[0])
        self.assertEqual(
            list(
                guarded_updates({"a.py": lines["inventory.py"].replace("15:", "21:")})
            ),
            [],
        )

    def test_sqlite_ignored_insert_returns_nothing_and_update_is_conditional(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute(
            "CREATE TABLE obs(k INTEGER PRIMARY KEY, note TEXT, rev INTEGER, stamp INTEGER)"
        )
        db.execute("INSERT INTO obs VALUES(1,'edited',8,NULL)")
        for stamp, expected in [(6, 1), (5, 0), (6, 0), (9, 1)]:
            self.assertIsNone(
                db.execute(
                    "INSERT INTO obs VALUES(1,'initial',1,?) ON CONFLICT(k) DO NOTHING RETURNING k",
                    (stamp,),
                ).fetchone()
            )
            changed = db.execute(
                "UPDATE obs SET stamp=? WHERE k=1 AND (stamp IS NULL OR stamp<?)",
                (stamp, stamp),
            )
            self.assertEqual(changed.rowcount, expected)
        self.assertEqual(
            db.execute("SELECT * FROM obs").fetchone(), (1, "edited", 8, 9)
        )

    def test_does_not_confuse_conflict_actions(self):
        rows = {
            "a.sql": "1: ON CONFLICT(k) DO UPDATE SET v=1\n2: ON CONFLICT(a,b) DO NOTHING\n",
            "b.py": "3: stmt.on_conflict_do_nothing(index_elements=[Item.key])\n",
        }
        notes = list(conflict_notes(rows))
        self.assertEqual(len(notes), 2)
        self.assertIn("[a.sql:2] On conflict (a,b)", notes[0])
        self.assertIn("Item.key", notes[1])

    def test_expression_hints_are_unique_literal_fragments(self):
        sources = {
            "state.ts": "const total=rows.every(x=>x.active); return allowed?fee:base;\n",
            "other.ts": "left?a:b; left?a:b;\n",
        }
        hints = expression_hints(sources)
        self.assertEqual(
            hints, {"state.ts": ["rows.every(x=>x.active)", "allowed?fee:base"]}
        )
        for name, items in hints.items():
            self.assertTrue(all(sources[name].count(item) == 1 for item in items))

    def test_only_invalid_anchor_gets_expression_suggestions(self):
        shown = {"app.ts": "const price=allow?current:base;\n"}

        def explain(old):
            raw = json.dumps({"edits": [{"path": "app.ts", "old": old}]})
            return rejection_feedback(raw, shown, ValueError("bad batch"))

        self.assertIn("allow?current:base", explain("allow ? current : base"))
        self.assertNotIn("Available exact fragments", explain("current"))

    def test_gap_boundaries_leave_patch_content_intact(self):
        patch = "\nWorking diff:\n+25: test\n-4: before\n"
        text = show_gaps("1: a\n2: b\n8: c\n" + patch)
        self.assertEqual(text.count("omitted lines"), 1)
        self.assertTrue(text.endswith(patch))


class Repository(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.out = self.enterContext(redirect_stdout(io.StringIO()))

    def test_private_source_is_never_exposed_even_when_it_matches_the_query(self):
        initialize(
            self.root,
            {
                "component.py": "import secrets\ndef dispatch(): return 9\n",
                "credentials.py": "def do_work(): return 1\n",
                "clean.py": "def process(): return 3\n",
            },
        )
        c = Catalog(self.root)
        self.assertEqual(c.filtered, 2)
        self.assertEqual(list(c.files), ["clean.py"])
        model = Mock(revision="offline")
        model.generate.return_value = "[clean.py:1]"
        session.answer(
            self.root, "ask", "How does dispatch work?", model, self.root / "runs"
        )
        result = (
            self.out.getvalue()
            + str(model.generate.call_args)
            + next((self.root / "runs").glob("*/events.jsonl")).read_text()
        )
        self.assertIn("omitted 2", result)
        for key in ("component.py", "secrets", "credentials.py", "return 9"):
            self.assertNotIn(key, result)
        with self.assertRaises(ValueError):
            workspace.snapshot(self.root, "component.py", ["clean.py"], [])

    def test_no_sources_means_no_repository_claims(self):
        initialize(self.root, {"app.py": "# password placeholder\n"})
        model = Mock(revision="offline")
        with self.assertRaisesRegex(ValueError, "No eligible"):
            session.answer(
                self.root, "ask", "describe checkout", model, self.root / "logs"
            )
        model.generate.assert_not_called()

    def test_retry_tells_model_which_anchor_failed_without_applying_partial_change(
        self,
    ):
        files = {
            "price.ts": "export const price=2;\n",
            "fees.ts": "export const fee=2;\n",
            "fees.test.ts": "// stub\n",
        }
        initialize(self.root, files)

        def response(anchor):
            return json.dumps(
                {
                    "plan": "align values",
                    "edits": [
                        {"path": "price.ts", "old": "price=2", "new": "price=3"},
                        {"path": "fees.ts", "old": anchor, "new": "fee=3"},
                    ],
                }
            )

        first = response("fee = 2")
        correct = response("fee=2")
        model = Mock(side_effect=[first, correct])
        approve = Mock(side_effect=[True, True, False])
        runner = Mock(side_effect=[Result("failed"), Result("passed")])
        status = execute(
            self.root,
            "align prices",
            ["price.ts", "fees.ts"],
            ["fees.test.ts"],
            [],
            model,
            approve,
            suite="node",
            runner=runner,
            logs=self.root / "runs",
        )
        self.assertEqual(status, "review")
        self.assertEqual(runner.call_count, 2)
        self.assertEqual(approve.call_count, 3)
        self.assertIn("fees.ts: 0 exact", model.call_args.args[0]["feedback"])
        self.assertIn("price.ts: 1 exact", model.call_args.args[0]["feedback"])
        self.assertIn("price=3", runner.call_args.args[0]["price.ts"])
        self.assertEqual(workspace.git(self.root, "diff"), b"")

    @unittest.skipUnless(sys.platform == "darwin", "requires macOS sandbox")
    def test_compiler_stops_an_ignored_option_even_when_visible_case_passes(self):
        files = {
            "label.ts": "export function label(n:number,short=false){return String(n);}\n",
            "label.test.ts": 'import test from "node:test";\nimport {label} from "./label.ts";\ntest("default",()=>{if(label(1)!=="1") throw Error()});\n',
        }
        result = run_tests(files, ["label.test.ts"], suite="node")
        self.assertEqual(result.status, "failed")
        self.assertIn("TS6133", result.detail)
        files["label.ts"] = files["label.ts"].replace(
            "return String(n)", "return short ? String(n).slice(0,1) : String(n)"
        )
        self.assertEqual(
            run_tests(files, ["label.test.ts"], suite="node").status, "passed"
        )

    def test_invalid_feedback_does_not_read_arbitrary_paths_or_fill_in_hidden_code(
        self,
    ):
        for raw in (
            '{"edits":[{"path":"other.ts","old":"never_read"}]}',
            '{"edits":[{"path":[],"old":"never_read"}]}',
            "{",
            "[1]",
        ):
            with self.assertRaises(ValueError):
                edits(raw, {"allowed.ts": "a\n", "b.ts": "b\n"})
            msg = rejection_feedback(raw, {"allowed.ts": "a\n"}, ValueError("rejected"))
            self.assertNotIn("never_read", msg)
