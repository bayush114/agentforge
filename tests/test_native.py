"""Guard the provider protocol without installing weights or importing an inference stack."""

import ctypes
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pilot.native import Native, OutputChannel
from pilot.setup_native import LOCK, obtain


class Steps:
    def __init__(self, chunks):
        self.resets = []
        self.chunks = iter(chunks)

    def forge_step(self, tokens, count, reset, nxt, buf, size):
        self.resets.append((count, reset))
        chunk = next(self.chunks)
        if chunk is None:
            return -3
        ctypes.memmove(buf, chunk, len(chunk))
        return len(chunk)


def adapter(chunks):
    obj = Native.__new__(Native)
    obj.key = "oss-metal"
    obj.lib = Steps(chunks)
    obj.max_input = 3
    return obj


class NativeProtocol(unittest.TestCase):
    def test_only_final_and_utf8_reassembly(self):
        chunks = [
            b"<|channel|>",
            b"analysis",
            b"<|message|>",
            b"hidden",
            b"<|end|>",
            b"<|start|>",
            b"assistant",
            b"<|channel|>",
            b"final",
            b"<|message|>",
            b"ok",
            b"\xc2",
            b"\xa3",
            b"<|end|>",
            b"extra",
            b"",
        ]
        obj = adapter(chunks + [b"extra", b""])
        rows = list(obj.stream([1, 2]))
        self.assertEqual("".join(part for part, *_ in rows), "ok£")
        self.assertEqual(rows[-1][1:], ("stop", len(chunks) - 1))
        self.assertEqual(obj.lib.resets, [(2, 1)] + [(1, 0)] * (len(chunks) - 1))
        self.assertFalse(any(s for s, *_ in obj.stream([3])))
        self.assertEqual(obj.lib.resets[-2], (1, 1))

    def test_malformed_marker_and_thinking(self):
        for key, parts in [
            (
                "oss-native",
                [
                    "final",
                    "<|message|>",
                    "wrong",
                    "<|channel|>",
                    "other",
                    "final",
                    "<|message|>",
                    "bad",
                ],
            ),
            ("gem12", ["<|channel>", "wrong", "<channel|>"]),
            ("qwen", ["<think>", "wrong", "</think>"]),
        ]:
            channel = OutputChannel(key)
            self.assertEqual("".join(map(channel.accept, parts)), "")

    def test_errors_never_claim_success(self):
        obj = adapter([None])
        for tokens in ([], [0, 0, 0, 0]):
            with self.assertRaises(ValueError):
                list(obj.stream(tokens))
        self.assertEqual(obj.lib.resets, [])
        with self.assertRaises(RuntimeError):
            list(obj.stream([0]))
        rows = list(adapter([b"hidden"] * 1536).stream([1]))
        self.assertEqual(rows[-1], ("", "length", 1536))
        self.assertFalse(any(x[0] for x in rows))

    def test_installer_fail_closed(self):
        self.assertTrue(
            all(
                spec["url"].startswith("https://") and len(spec["sha256"]) == 64
                for spec in LOCK.values()
            )
        )
        with (
            TemporaryDirectory() as tmp,
            patch("pilot.setup_native.subprocess.run") as call,
        ):
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                obtain("gem12.gguf", root, True)
            path = root / "gem12.gguf"
            path.write_bytes(b"x")
            with self.assertRaises(ValueError):
                obtain(path.name, root, True)
            (root / "qwen.gguf").symlink_to(path)
            with self.assertRaises(ValueError):
                obtain("qwen.gguf", root, True)
            call.assert_not_called()

    def test_reject_unlisted_model(self):
        with patch("pilot.native.c.CDLL") as load, self.assertRaises(KeyError):
            Native("../other", Path("."))
        load.assert_not_called()
