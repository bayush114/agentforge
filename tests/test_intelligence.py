import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from agentforge import session, workspace
from agentforge.diagnostics import ensure_visible, trace
from agentforge.discovery import Catalog
from agentforge.engine import execute
from agentforge.examples import initialize
from agentforge.memory import Memory
from agentforge.model import PromptOverflow
from agentforge.retrieval import citations
from agentforge.runner import Result


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.store = self.root / "private"
        self.out = self.enterContext(redirect_stdout(io.StringIO()))


class Understanding(Project):
    def test_two_hops_beyond_first_windows(self):
        initialize(
            self.root,
            {
                "screen.tsx": 'import {submit} from "./store";\nconst handleCheckout = () => submit();\n',
                "store.ts": 'import {writeOrder} from "./repo";\nexport function submit(){return writeOrder();}\n',
                "repo.ts": "// unrelated details\n" * 2200
                + "export function writeOrder(){return 42;}\n",
                "secret.ts": "export function dontRead() {}\n",
                "old.ts": "const password = 'synthetic';\n",
            },
        )
        c = Catalog(self.root)
        self.assertEqual(set(c.files), {"repo.ts", "screen.tsx", "store.ts"})
        selected, _ = c.context("Trace handleCheckout", "explain")
        self.assertIn("2201: export function writeOrder", selected["repo.ts"])
        self.assertLessEqual(sum(map(len, selected.values())), 11500)
        self.assertIn("referenced by screen.tsx", next(c.dependencies("store.ts")))

    def test_dependency_command_does_not_report_generic_word_matches_as_imports(self):
        initialize(
            self.root,
            {
                "button.ts": "const state = false;\n",
                "client.ts": "export function submit(state: boolean) {return state;}\n",
                "screen.tsx": 'import {submit} from "./client";\n',
            },
        )
        row = next(Catalog(self.root).dependencies("client.ts"))
        self.assertIn("referenced by screen.tsx", row)
        self.assertNotIn("button.ts", row)

    def test_java_and_migration_are_searchable_but_never_editable(self):
        initialize(
            self.root,
            {
                "Orders.java": "public final class Orders {\n  public static int count() { return 0; }\n}\n",
                "schema.sql": "CREATE TABLE orders(id INTEGER);\nCREATE UNIQUE INDEX orders_id ON orders(id);\n",
                "Read.java": "class Read { Orders source; }\n",
            },
        )
        c = Catalog(self.root)
        self.assertIn("Orders.java:1  Orders", list(c.definitions("orders")))
        self.assertEqual(list(c.definitions("count")), ["Orders.java:2  count"])
        self.assertEqual(list(c.definitions("orders_id")), ["schema.sql:2  orders_id"])
        self.assertIn("uses Orders.java", next(c.dependencies("Read.java")))
        with self.assertRaises(ValueError):
            c.select("Change Orders.java")
        with self.assertRaises(ValueError):
            workspace.snapshot(self.root, "Orders.java", ["Read.java"], [])

    def test_reference_requires_shown_content_and_valid_range(self):
        shown = {"a.py": "2: b\n3: c\n4: imagined\n"}
        good, bad = citations(
            "[a.py:L2-L3] [a.py:1] [a.py:4] [b.py:2] [a.py:2-9000]",
            {"a.py": "a\nb\nc\nd\n"},
            shown,
        )
        self.assertEqual(good, {"a.py:2-3": "b"})
        self.assertEqual(len(bad), 4)

    def test_literal_write_and_loop_evidence_stays_in_visible_windows(self):
        from agentforge.retrieval import trace_points

        evidence = trace_points(
            "Why does current_state change?",
            {
                "queue.ts": "11: } while (retry);\n12: current_state = result;\n+ changed code"
            },
        )
        self.assertEqual(
            evidence,
            ["[queue.ts:11] } while (retry);", "[queue.ts:12] current_state = result;"],
        )

    def test_dense_question_reselects_and_verifies_only_reduced_scope(self):
        initialize(
            self.root, {"orders.py": "# invoice processing and calculation\n" * 600}
        )
        model = Mock(revision="local")
        model.generate.side_effect = [PromptOverflow(), "see [orders.py:200]"]
        session.answer(
            self.root,
            "explain",
            "Explain invoice processing",
            model,
            self.root / "logs",
        )
        first, last = [
            call.args[0]["excerpts"]["orders.py"]
            for call in model.generate.call_args_list
        ]
        self.assertIn("200: ", first)
        self.assertNotIn("200: ", last)
        self.assertIn("Unverified", self.out.getvalue())

    def test_design_distinguishes_lookup_and_unique_declarations(self):
        initialize(
            self.root,
            {
                "migration.sql": """CREATE INDEX order_lookup ON orders(id);
create unique index if not exists "by_account" on orders(account,id);
-- CREATE UNIQUE INDEX fake ON orders(id);
"""
            },
        )
        model = Mock(revision="local")
        model.generate.return_value = "[migration.sql:1]"
        session.answer(
            self.root, "design", "Can we retry orders?", model, self.root / "logs"
        )
        evidence = model.generate.call_args.args[0]["trace_points"]
        self.assertEqual(len(evidence), 2)
        self.assertIn(
            "[migration.sql:1] order_lookup is a plain non-unique index", evidence[0]
        )
        self.assertIn('"by_account" declares UNIQUE', evidence[1])
        self.assertIn("permits duplicates", self.out.getvalue())

    def test_question_flags_unsupported_citation(self):
        initialize(self.root, {"main.py": "def checkout(): return 42\n"})
        model = Mock(revision="local")
        model.generate.return_value = "[main.py:1] [main.py:99]"
        session.answer(self.root, "debug", "trace checkout", model, self.root / "logs")
        self.assertIn("Source lines checked", self.out.getvalue())
        self.assertIn("Unverified", self.out.getvalue())
        self.assertNotIn(
            "trace checkout",
            next((self.root / "logs").glob("*/events.jsonl")).read_text(),
        )


class Remember(Project):
    def setUp(self):
        super().setUp()
        initialize(self.root, {"code.py": "item=1\n"})
        self.mem = Memory(self.root, self.store)

    def test_opt_in_permissions_isolation_staleness_erasure(self):
        m = self.mem
        with self.assertRaises(ValueError):
            m.remember("Test the queue")
        self.assertFalse(self.store.exists())
        m.switch(True)
        m.remember("Use integer cents")
        m.checkpoint("Explain orders", "Inspect the queue")
        self.assertEqual(m.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.store.stat().st_mode & 0o777, 0o700)
        fresh = Memory(self.root, self.store)
        self.assertEqual(fresh.resume()["next"], "Inspect the queue")
        self.assertFalse(Memory(self.root.parent, self.store).enabled)
        workspace.git(
            self.root,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=a@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "new head",
        )
        with self.assertRaisesRegex(ValueError, "HEAD changed"):
            fresh.resume()
        fresh.switch(False)
        with self.assertRaises(ValueError):
            Memory(self.root, self.store).resume()
        fresh.erase()
        self.assertFalse(fresh.path.exists())
        self.assertEqual(fresh.notes, [])

    def test_unsafe_storage_and_sensitive_notes(self):
        self.mem.switch(True)
        for note in [
            "token=example",
            "a@example.invalid",
            "password: example",
            "a\nb",
            "x" * 801,
        ]:
            with self.assertRaises(ValueError):
                self.mem.remember(note)
        self.mem.path.chmod(0o644)
        with self.assertRaises(ValueError):
            Memory(self.root, self.store)
        self.mem.path.chmod(0o600)
        os.link(self.mem.path, self.root / "other")
        with self.assertRaises(ValueError):
            Memory(self.root, self.store)

    def test_learning_has_no_memory_and_resume_cannot_replay_tools(self):
        self.mem.switch(True)
        self.mem.remember("Check integer cents")
        self.mem.checkpoint("/edit change code.py", "test it")
        model = Mock(key="9b", revision="local")
        model.generate.return_value = "ok"
        with (
            patch("agentforge.session.Memory", return_value=self.mem),
            patch("agentforge.session.repair") as edit,
            patch("agentforge.session.Journal"),
            patch(
                "builtins.input",
                side_effect=[
                    "/resume",
                    "/learn Java records",
                    "Explain code.py",
                    "/memory off",
                    "Explain code.py",
                    "/quit",
                ],
            ),
        ):
            session.chat(self.root, model)
        edit.assert_not_called()
        learn, active, disabled = [c.args[0] for c in model.generate.call_args_list]
        self.assertEqual(set(learn), {"question", "scope", "excerpts"})
        self.assertEqual(learn["excerpts"], {})
        self.assertIn("user_project_notes", active)
        self.assertIn("prior_discussion", active)
        self.assertNotIn("user_project_notes", disabled)
        self.assertNotIn("prior_discussion", disabled)


class Debugging(Project):
    def test_trace_from_test_to_declaration(self):
        files = {
            "a.py": "def charge(): pass\n",
            "test_a.py": "from a import charge\nassert charge()==1\n",
        }
        for frame in ('File "/tmp/test_a.py", line 2', "test_a.py:2: AssertionError"):
            hits, names = trace(files, ["test_a.py"], frame)
            self.assertEqual(hits["a.py"], [1])
            self.assertEqual(names, ["charge at a.py:1"])
        self.assertEqual(
            trace({"a.ts": "a\n"}, [], "at /tmp/a.js:1:4")[0], {"a.ts": [1]}
        )

    def test_token_refocus_does_not_consume_proposal_or_increase_write_scope(self):
        source = "".join(f"# row {i}\n" for i in range(900)) + "def quote(): return 0\n"
        initialize(
            self.root,
            {"a.py": source, "test_a.py": "from a import quote\nassert quote()==1\n"},
        )
        shown = []

        def model(request):
            shown.append(request["editable"]["a.py"])
            if len(shown) == 1:
                raise PromptOverflow()
            return json.dumps(
                {"plan": "change", "old": "# row 800", "new": "# changed"}
            )

        runner = Mock(return_value=Result("failed"))
        status = execute(
            self.root,
            "fix quote",
            "a.py",
            ["test_a.py"],
            [],
            model,
            lambda _: True,
            attempts=1,
            runner=runner,
            logs=self.root / "logs",
        )
        self.assertEqual(status, "exhausted")
        self.assertEqual(runner.call_count, 1)
        self.assertIn("# row 800", shown[0])
        self.assertNotIn("# row 800", shown[1])

    def test_refuse_omitted_or_cross_gap_edits(self):
        for old in ("hidden", "a\n…\nb"):
            with self.assertRaises(ValueError):
                ensure_visible({"old": old}, {"a.py": "a\n…\nb"})

    def exercise(self, runner):
        source = "# unrelated\n" * 3200 + "def quote(n):\n    return n-1\n"
        initialize(
            self.root,
            {
                "a.py": source,
                "test_a.py": "from a import quote\nimport unittest\nclass T(unittest.TestCase):\n    def test_price(self): self.assertEqual(quote(1),1)\n",
                "test_edge.py": "from a import quote\nimport unittest\nclass T(unittest.TestCase):\n    def test_edge(self): self.assertEqual(quote(2),2)\n",
            },
        )

        def model(request):
            self.assertIn("return n-1", request["editable"]["a.py"])
            self.assertLess(len(request["editable"]["a.py"]), 14500)
            if "feedback" in request:
                self.assertIn("2", request["feedback"]["diagnostic"])
            return json.dumps(
                {
                    "plan": "test",
                    "old": "return n-1",
                    "new": "return n" if "feedback" in request else "return 1",
                }
            )

        return execute(
            self.root,
            "fix quote",
            "a.py",
            ["test_a.py"],
            [],
            model,
            lambda _: True,
            runner=runner,
            regressions=["test_edge.py"],
            logs=self.root / "logs",
        )

    def test_regression_failure_blocks_write_and_full_copy_reaches_runner(self):
        runner = Mock(
            side_effect=[
                Result("failed"),
                Result("passed"),
                Result("failed", "expected 2"),
                Result("passed"),
                Result("failed", "still wrong"),
            ]
        )
        self.assertEqual(self.exercise(runner), "exhausted")
        self.assertEqual(runner.call_args.args[1], ["test_edge.py"])
        self.assertGreater(len(runner.call_args.args[0]["a.py"]), 38000)
        self.assertIn("return n-1", (self.root / "a.py").read_text())

    @unittest.skipUnless(sys.platform == "darwin", "requires macOS sandbox-exec")
    def test_real_regression_suite_recovers_on_second_proposal(self):
        self.assertEqual(self.exercise(None), "applied")
        self.assertTrue((self.root / "a.py").read_text().endswith("return n\n"))
