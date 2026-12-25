"""A fixed, disposable repository. No user inputs or custom code paths."""

import tempfile
from pathlib import Path

from .workspace import git

SOURCE = '''def batches(count, size):
    """Number of batches needed to process count items."""
    return count // size
'''
TEST = """import unittest
from queue_math import batches


class BatchTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(batches(0, 5), 0)

    def test_exact(self):
        self.assertEqual(batches(10, 5), 2)

    def test_partial(self):
        self.assertEqual(batches(11, 5), 3)

    def test_large(self):
        self.assertEqual(batches(10**20 + 1, 10), 10**19 + 1)
"""
TARGET = "queue_math.py"
TESTS = ["test_queue.py"]
TASK = "Fix batches for nonnegative counts and positive sizes. Count any partial final batch. Use exact integer arithmetic even for huge inputs."


def fixture(root):
    git(root, "init", "-q", "--template=")
    (root / TARGET).write_text(SOURCE)
    (root / TESTS[0]).write_text(TEST)
    git(root, "add", "--", TARGET, *TESTS)
    git(
        root,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-qm",
        "Reproduce partial batch undercount",
    )


def demo(execute, model):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        fixture(root)
        return execute(root, TASK, TARGET, TESTS, [], model, lambda action: True)
