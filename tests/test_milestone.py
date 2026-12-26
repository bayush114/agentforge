import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from agentforge import workspace
from agentforge.discovery import Catalog
from agentforge.engine import edits, execute
from agentforge.examples import CASES, PY, TS, initialize
from agentforge.runner import Result, run_tests
from agentforge.session import answer, chat

REPAIR = {
    "pytest": [
        ("units // capacity", "(units + capacity - 1) // capacity"),
        ("subtotal > threshold", "subtotal >= threshold"),
    ],
    "node": [
        ("tag.trim()", "tag.trim().toLowerCase()"),
        ("cleaned.sort()", "Array.from(new Set(cleaned))"),
    ],
}


def response(key):
    return json.dumps(
        {
            "plan": "repair both modules",
            "edits": [
                {"path": n, "old": a, "new": b}
                for n, (a, b) in zip(CASES[key][1], REPAIR[key])
            ],
        }
    )


class Repo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.logs = Path(tmp.name).resolve() / "logs"
        self.root = self.logs.parent / "repo"
        self.root.mkdir()
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def solve(self, key="pytest", runner=None, approve=lambda _: True, replies=None):
        task, files = CASES[key]
        initialize(self.root, files)
        sources, tests, context = Catalog(self.root).select(task)
        model = Mock(side_effect=replies or [response(key)])
        return execute(
            self.root,
            task,
            sources,
            tests,
            context,
            model,
            approve,
            logs=self.logs,
            suite=key,
            runner=runner,
        )


class TransactionTests(Repo):
    def test_identical_retry_not_executed_twice(self):
        runner = Mock(return_value=Result("failed", "not right"))
        self.assertEqual(
            self.solve(runner=runner, replies=[response("pytest")] * 2), "exhausted"
        )
        self.assertEqual(runner.call_count, 2)
        self.assertEqual(workspace.git(self.root, "diff"), b"")

    def test_undo_previews_all_and_preserves_unrelated_files(self):
        extra = self.root / "note"
        extra.write_text("mine")
        self.assertEqual(self.solve(runner=lambda *_: Result("passed")), "applied")
        run = next(self.logs.iterdir())
        self.assertEqual((run / "verified.diff").read_text().count("--- a/"), 2)
        workspace.git(self.root, "apply", "--check", str(run / "rollback.diff"))
        self.assertEqual(workspace.undo(self.root, run, lambda _: False), "declined")
        self.assertEqual(workspace.undo(self.root, run, lambda _: True), "rolled back")
        self.assertEqual(workspace.git(self.root, "diff"), b"")
        self.assertEqual(extra.read_text(), "mine")
        self.assertEqual(workspace.undo(self.root, run, lambda _: True), "unchanged")

    def test_stale_undo_rejected_before_any_replacement(self):
        self.solve(runner=lambda *_: Result("passed"))
        (self.root / "pricing.py").write_text("someone else\n")
        prior = workspace.git(self.root, "diff")
        with self.assertRaises(ValueError):
            workspace.undo(self.root, next(self.logs.iterdir()), lambda _: True)
        self.assertEqual(workspace.git(self.root, "diff"), prior)

    def test_failure_during_second_rename_restores_first(self):
        real = os.replace
        calls = []

        def interrupt(src, dest):
            calls.append(dest.name)
            if len(calls) == 2:
                raise OSError("simulated full disk")
            real(src, dest)

        with (
            patch("agentforge.workspace.os.replace", side_effect=interrupt),
            self.assertRaises(OSError),
        ):
            self.solve(runner=lambda *_: Result("passed"))
        self.assertEqual(len(calls), 3)
        self.assertEqual(workspace.git(self.root, "status", "--porcelain"), b"")

    def test_changed_dependency_aborts_before_apply(self):
        count = 0

        def accept(_):
            nonlocal count
            count += 1
            if count == 3:
                (self.root / "test_shipping.py").write_text("# local change\n")
            return True

        with self.assertRaises(ValueError):
            self.solve(approve=accept, runner=lambda *_: Result("passed"))
        for name in ("pricing.py", "packing.py"):
            self.assertEqual((self.root / name).read_text(), PY[name])

    def test_disallow_duplicate_paths_test_edits_and_traversal(self):
        for bad in ("packing.py", "test_shipping.py", "../pricing.py", None):
            msg = json.loads(response("pytest"))
            msg["edits"][1]["path"] = bad
            with self.assertRaises(ValueError):
                edits(json.dumps(msg), {n: PY[n] for n in list(PY)[:2]})


class DiscoveryTests(Repo):
    def test_planning_includes_actual_declarations(self):
        initialize(self.root, PY)
        backend = Mock(revision="fixture")
        backend.generate.return_value = "plan"
        answer(self.root, "plan", "configure shipping rates", backend, self.logs)
        request = backend.generate.call_args.args[0]
        signature = "pricing.py 4: def quote(units: int, subtotal: int, threshold: int = 5000) -> int:"
        self.assertIn(signature, request["existing_declarations"])
        self.assertIn(signature, self.output.getvalue())

    def test_followups_stay_bounded_and_exclude_standalone_learning(self):
        initialize(self.root, PY)
        backend = Mock(revision="fixture")
        backend.generate.return_value = "local"
        history = []
        for i in range(4):
            answer(self.root, "ask", str(i), backend, self.logs, history)
        req = backend.generate.call_args.args[0]
        self.assertEqual([h["question"] for h in req["prior_discussion"]], ["1", "2"])
        answer(self.root, "learn", "design", backend, self.logs, history)
        self.assertNotIn("prior_discussion", backend.generate.call_args.args[0])
        self.assertFalse(backend.generate.call_args.args[0]["excerpts"])

    def test_dependencies_precede_callers(self):
        initialize(self.root, PY)
        self.assertEqual(
            Catalog(self.root).select("fix shipping quote in pricing.py")[0],
            ["packing.py", "pricing.py"],
        )

    def test_search_and_import_ranking(self):
        initialize(
            self.root,
            {**PY, **TS, "other.py": "pass\n", "k.py": "api_key = 'placeholder'\n"},
        )
        (self.root / "local.py").write_text("quote = 1\n")
        catalog = Catalog(self.root)
        self.assertNotIn("local.py", catalog.files)
        self.assertNotIn("k.py", catalog.files)
        self.assertEqual(catalog.links["index.ts"], {"normalize.ts"})
        self.assertEqual(catalog.links["pricing.py"], {"packing.py"})
        self.assertIn("pricing.py:4:", next(catalog.find("def quote")))
        self.assertEqual(
            set(catalog.select("fix shipping quote in pricing.py")[0]),
            {"packing.py", "pricing.py"},
        )
        self.assertEqual(
            set(catalog.select("index.ts tag order")[0]), {"index.ts", "normalize.ts"}
        )

    def test_symlink_and_large_files_are_omitted(self):
        initialize(self.root, {**TS, "big.ts": "a" * 130000})
        path = self.root / "index.ts"
        path.unlink()
        path.symlink_to("normalize.ts")
        self.assertEqual(
            set(Catalog(self.root).files), {"tags.test.ts", "normalize.ts"}
        )

    def test_read_only_modes_have_no_tools_and_review_diff(self):
        initialize(self.root, PY)
        (self.root / "pricing.py").write_text(PY["pricing.py"].replace("325", "450"))
        state = workspace.git(self.root, "diff")
        backend = Mock(revision="fixture")
        backend.generate.return_value = "read-only"
        with patch("agentforge.session.execute", side_effect=AssertionError):
            for mode in ("ask", "plan", "explain", "learn", "review"):
                answer(self.root, mode, "check pricing", backend, self.logs)
        request = backend.generate.call_args.args[0]
        self.assertIn("+    return count * 450", request["excerpts"]["pricing.py"])
        self.assertEqual(state, workspace.git(self.root, "diff"))
        self.assertEqual(len(list(self.logs.glob("*/events.jsonl"))), 5)

    def test_natural_language_defaults_to_read_only(self):
        with (
            patch("builtins.input", side_effect=["fix everything", "/quit"]),
            patch("agentforge.session.answer") as ask,
            patch("agentforge.session.repair") as write,
        ):
            chat(self.root, Mock())
        self.assertEqual(ask.call_args.args[1:3], ("ask", "fix everything"))
        write.assert_not_called()


@unittest.skipUnless(sys.platform == "darwin", "requires macOS sandbox")
class Integration(Repo):
    def recovery(self, key):
        fault = json.loads(response(key))
        fault["edits"][0]["new"] = "0" if key == "pytest" else '""'
        self.assertEqual(
            self.solve(key, replies=[json.dumps(fault), response(key)]), "applied"
        )
        log = next(self.logs.glob("*/events.jsonl")).read_text().splitlines()
        self.assertEqual(
            [e["status"] for e in map(json.loads, log) if e["event"] == "tests"],
            ["failed", "failed", "passed"],
        )
        self.assertEqual(
            len(workspace.git(self.root, "diff", "--name-only").splitlines()), 2
        )

    def test_pytest_recovery(self):
        self.recovery("pytest")

    def test_node_recovery(self):
        self.recovery("node")

    def test_type_errors_fail_even_if_runtime_assertions_pass(self):
        name = "a.test.ts"
        code = 'import test from "node:test"; const x: string = 1; test("ok",()=>{});'
        result = run_tests({name: code}, [name], suite="node")
        self.assertEqual(result.status, "failed")
        self.assertIn("TS2322", result.detail)

    def test_pytest_skip_does_not_pass(self):
        name = "test_empty.py"
        self.assertEqual(
            run_tests(
                {name: "import pytest\ndef test_skip(): pytest.skip()"},
                [name],
                suite="pytest",
            ).status,
            "failed",
        )

    def test_node_restricts_io(self):
        name = "check.test.ts"
        code = """import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {spawnSync} from 'node:child_process';
test('no outside access',()=>{
  assert.throws(()=>fs.readFileSync('/etc/hosts'), /EPERM|EACCES/);
  assert.ok(spawnSync('/usr/bin/true').error);
});
"""
        result = run_tests({name: code}, [name], suite="node")
        self.assertEqual(result.status, "passed", result.detail)
