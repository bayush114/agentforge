import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from test_engine import FIX, response

from agentforge.demo import TARGET, TASK, TESTS, fixture
from agentforge.engine import execute
from agentforge.runner import run_tests, sandbox


class FailClosed(unittest.TestCase):
    def test_no_unrestricted_fallback(self):
        with patch("sys.platform", "unsupported"), self.assertRaises(RuntimeError):
            sandbox(Path("/tmp"))


@unittest.skipUnless(sys.platform == "darwin", "requires macOS sandbox-exec")
class Integration(unittest.TestCase):
    def test_timeout(self):
        self.assertEqual(
            run_tests({"loop.py": "while True: pass"}, ["loop.py"], 0.4).status,
            "timeout",
        )

    def test_cannot_skip_suite(self):
        for body in ("pass", "raise SystemExit(0)"):
            self.assertEqual(
                run_tests({"empty.py": body}, ["empty.py"]).status, "failed"
            )

    def test_restrict_files_network_environment_and_processes(self):
        with tempfile.TemporaryDirectory() as directory:
            sentinel = Path(directory).resolve() / "probe"
            sentinel.write_text("outside")
            body = f"""import os, pathlib, socket, subprocess, unittest
class Boundary(unittest.TestCase):
    def test_isolated(self):
        self.assertNotIn("FORGE_CANARY", os.environ)
        path = pathlib.Path({str(sentinel)!r})
        with self.assertRaises(PermissionError):
            path.read_text()
        with self.assertRaises(PermissionError):
            path.write_text('changed')
        with self.assertRaises(PermissionError):
            subprocess.run(['/usr/bin/true'])
        with self.assertRaises(PermissionError), socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
"""
            with patch.dict("os.environ", {"FORGE_CANARY": "synthetic"}):
                result = run_tests({"probe.py": body}, ["probe.py"])
            self.assertEqual(result.status, "passed", result.detail)
            self.assertEqual(sentinel.read_text(), "outside")

    def test_real_git_and_unittest_recovery(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            root = Path(directory).resolve()
            fixture(root)
            replies = iter([response("0"), FIX])
            status = execute(
                root,
                TASK,
                TARGET,
                TESTS,
                [],
                lambda _: next(replies),
                lambda _: True,
                logs=root / "logs",
            )
            self.assertEqual(status, "applied")
            self.assertIn("size - 1", (root / TARGET).read_text())
