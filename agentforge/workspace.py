"""Read only explicitly selected, unmodified blobs from a personal repository."""

import difflib
import os
import re
import subprocess
from pathlib import Path

SAFE = re.compile(r"(?:[A-Za-z0-9_][A-Za-z0-9_-]*/)*[A-Za-z0-9_][A-Za-z0-9_-]*\.py")
PRIVATE = re.compile(
    r"secret|credential|password|private_key|access_token|api_key|-----BEGIN .* KEY|gh[pousr]_|sk-[a-z0-9]{18}",
    re.IGNORECASE,
)


def git(root, *args, data=None):
    return subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", *args],
        cwd=root,
        input=data,
        capture_output=True,
        env={
            "PATH": os.defpath,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_NO_LAZY_FETCH": "1",
        },
        check=True,
        timeout=10,
    ).stdout


def snapshot(root, target, tests, context):
    names = [target, *tests, *context]
    if not tests or len(names) > 12 or len(set(map(str.casefold, names))) != len(names):
        raise ValueError("Choose distinct inputs, including tests, at most 12 files")
    if any(not SAFE.fullmatch(n) or PRIVATE.search(n) for n in names):
        raise ValueError(
            "Choose ordinary relative Python paths without sensitive names"
        )
    if Path(target).name.startswith("test_") or "tests" in Path(target).parts:
        raise ValueError("Do not edit a test")
    if git(root, "rev-parse", "--show-prefix").strip():
        raise ValueError("Use the repository root")
    head = git(root, "rev-parse", "--verify", "HEAD").decode().strip()
    files = {}
    remaining = 20000
    for name in names:
        path = root / name
        if (
            path.resolve() != path
            or not path.is_file()
            or path.stat().st_size > remaining
        ):
            raise ValueError("Refusing link, missing file or oversized input")
        entry = git(root, "ls-tree", "-z", head, "--", name)
        if not entry.startswith((b"100644 blob ", b"100755 blob ")):
            raise ValueError("Only tracked regular files are supported")
        blob = entry.split(b"\t", 1)[0].split()[-1]
        raw = path.read_bytes()
        if git(root, "hash-object", "--stdin", data=raw).strip() != blob:
            raise ValueError("Selected file has changes")
        if git(root, "ls-files", "--stage", "-z", "--", name).split(b"\t")[
            0
        ].split() != [entry[:6], blob, b"0"]:
            raise ValueError("Selected index entry has changes")
        text = raw.decode()
        if (
            not text.endswith("\n")
            or "\r" in text
            or "\0" in text
            or PRIVATE.search(text)
        ):
            raise ValueError(
                "Expected LF-terminated UTF-8 code without suspected secrets"
            )
        files[name] = text
        remaining -= len(raw)
    return head, files


def diff(name, original, proposed):
    return "".join(
        difflib.unified_diff(
            original.splitlines(True),
            proposed.splitlines(True),
            "a/" + name,
            "b/" + name,
        )
    )


def apply(root, before, target, tests, context, patch):
    if snapshot(root, target, tests, context) != before:
        raise ValueError("Repository changed during review")
    git(root, "apply", "--check", "--whitespace=nowarn", "-", data=patch.encode())
    git(root, "apply", "--whitespace=nowarn", "-", data=patch.encode())
