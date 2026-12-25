import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock

from agentforge import workspace
from agentforge.demo import SOURCE, TARGET, TASK, TESTS, fixture
from agentforge.engine import execute, proposal
from agentforge.runner import Result


def response(new):
    return json.dumps(
        {"plan": "Fix rounding and test", "old": "count // size", "new": new}
    )


FIX = response("(count + size - 1) // size")


class EngineTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        fixture(self.root)
        self.file = self.root / TARGET
        self.logs = self.root / "logs"
        self.enterContext(redirect_stdout(io.StringIO()))

    def run_task(self, replies, approvals, results, **kwargs):
        self.model = Mock(side_effect=replies)
        self.runner = Mock(side_effect=results)
        return execute(
            self.root,
            TASK,
            TARGET,
            TESTS,
            [],
            self.model,
            Mock(side_effect=approvals),
            runner=self.runner,
            logs=self.logs,
            **kwargs,
        )

    def events(self):
        return [
            json.loads(line)
            for line in next(self.logs.glob("*/events.jsonl")).read_text().splitlines()
        ]

    def test_failed_patch_repaired_with_diagnostic_and_original_source(self):
        (self.root / "extra.py").write_text("untouched")
        status = self.run_task(
            [response("0"), FIX],
            [True] * 4,
            [Result("failed"), Result("failed", "expected 3"), Result("passed")],
        )
        self.assertEqual(status, "applied")
        self.assertIn(
            "expected 3", self.model.call_args.args[0]["feedback"]["diagnostic"]
        )
        self.assertEqual(self.model.call_args.args[0]["editable"][TARGET], SOURCE)
        self.assertNotIn("extra.py", self.runner.call_args.args[0])
        self.assertEqual((self.root / "extra.py").read_text(), "untouched")
        self.assertIn("size - 1", self.file.read_text())
        self.assertEqual(workspace.git(self.root, "diff", "--cached"), b"")
        self.assertEqual(len(list(self.logs.glob("*/attempt-*.diff"))), 2)
        self.assertNotIn(TASK, str(self.events()))
        self.assertEqual(self.events()[-1]["status"], "applied")

    def test_invalid_json_and_syntax_consume_budget(self):
        self.assertEqual(
            self.run_task(["{}", response("1\nreturn 1")], [True], [Result("failed")]),
            "exhausted",
        )
        self.assertEqual(self.runner.call_count, 1)
        self.assertEqual(self.model.call_count, 2)
        self.assertEqual(self.file.read_text(), SOURCE)

    def test_failed_tests_never_apply(self):
        self.assertEqual(
            self.run_task(
                [FIX], [True, True], [Result("failed"), Result("timeout")], attempts=1
            ),
            "exhausted",
        )
        self.assertFalse(list(self.logs.glob("*/verified.diff")))
        self.assertEqual(self.file.read_text(), SOURCE)

    def test_baseline_refusal_never_calls_model(self):
        self.assertEqual(self.run_task([], [False], []), "declined")
        self.runner.assert_not_called()
        self.model.assert_not_called()

    def test_patch_refusal_never_runs_candidate(self):
        self.assertEqual(
            self.run_task([FIX], [True, False], [Result("failed")]), "declined"
        )
        self.assertEqual(self.runner.call_count, 1)
        self.assertEqual(self.file.read_text(), SOURCE)

    def test_review_only_patch_is_applicable(self):
        result = self.run_task(
            [FIX], [True, True, False], [Result("failed"), Result("passed")]
        )
        self.assertEqual(result, "review")
        self.assertEqual(self.file.read_text(), SOURCE)
        patch = next(self.logs.glob("*/verified.diff"))
        workspace.git(self.root, "apply", "--check", str(patch))
        self.assertEqual(patch.parent.stat().st_mode & 0o077, 0)

    def test_stale_inputs_preserved(self):
        before = workspace.snapshot(self.root, TARGET, TESTS, [])
        self.file.write_text("# new work\n")
        with self.assertRaises(ValueError):
            workspace.apply(self.root, before, TARGET, TESTS, [], "")
        self.assertEqual(self.file.read_text(), "# new work\n")

    def test_staged_changes_preserved_even_when_disk_matches_head(self):
        self.file.write_text("# staged\n")
        workspace.git(self.root, "add", TARGET)
        self.file.write_text(SOURCE)
        with self.assertRaises(ValueError):
            workspace.snapshot(self.root, TARGET, TESTS, [])
        self.assertEqual(workspace.git(self.root, "show", ":" + TARGET), b"# staged\n")

    def test_path_and_input_boundaries(self):
        (self.root / "link.py").symlink_to(self.file)
        for name in (
            "../other.py",
            "/tmp/private.py",
            "link.py",
            "secret.py",
            "untracked.py",
            ".env",
            "-option.py",
            "QUEUE_MATH.py",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                workspace.snapshot(self.root, TARGET, TESTS, [name])

    def test_unrelated_or_ambiguous_replacements_rejected(self):
        for raw in (
            "[]",
            "malformed",
            FIX,
            response("1\x1b"),
            response("1\nreturn 1"),
            response("1 # api_key"),
            FIX[:-1] + ', "command":"exit"}',
        ):
            with self.subTest(raw=raw), self.assertRaises((ValueError, SyntaxError)):
                proposal(raw, SOURCE + SOURCE if raw == FIX else SOURCE)

    def test_illegal_budget_before_tests(self):
        with self.assertRaises(ValueError):
            self.run_task([], [], [], attempts=4)
        self.assertEqual(self.events()[-1]["event"], "error")
