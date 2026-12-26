"""Read only explicitly selected, unmodified blobs from a personal repository."""

import difflib
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

SAFE = re.compile(
    r"(?:[A-Za-z0-9_][A-Za-z0-9_-]*/)*[A-Za-z0-9_][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*\.(?:py|ts)"
)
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


def is_test(name):
    path = Path(name)
    return (
        bool({"tests", "test", "__tests__"} & set(path.parts))
        or path.name.startswith("test_")
        or path.name.endswith(("_test.py", ".test.ts", ".spec.ts", "conftest.py"))
    )


def targets(target):
    return [target] if isinstance(target, str) else list(target)


def snapshot(root, target, tests, context):
    edits = targets(target)
    names = [*edits, *tests, *context]
    if not 1 <= len(edits) <= 5 or len({Path(n).suffix for n in names}) != 1:
        raise ValueError("Choose 1–5 source files and tests of the same language")
    if not tests or len(names) > 32 or len(set(map(str.casefold, names))) != len(names):
        raise ValueError("Choose distinct inputs, including tests, at most 32 files")
    if any(not SAFE.fullmatch(n) or PRIVATE.search(n) for n in names):
        raise ValueError(
            "Choose ordinary relative source paths without sensitive names"
        )
    if any(is_test(n) for n in edits):
        raise ValueError("Do not edit a test")
    if git(root, "rev-parse", "--show-prefix").strip():
        raise ValueError("Use the repository root")
    head = git(root, "rev-parse", "--verify", "HEAD").decode().strip()
    files = {}
    remaining = 512_000
    for name in names:
        path = root / name
        if (
            path.resolve() != path
            or not path.is_file()
            or path.stat().st_nlink != 1
            or path.stat().st_size > min(256_000, remaining)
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


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def checked(root, name):
    if not SAFE.fullmatch(name) or PRIVATE.search(name) or is_test(name):
        raise ValueError("Invalid source path")
    path = root / name
    if (
        path.resolve() != path
        or not path.is_file()
        or path.stat().st_nlink != 1
        or path.stat().st_size > 280_000
    ):
        raise ValueError("Unsafe file")
    return path


def replace_all(root, original, updates):
    """Pre-stage every file. Recover on errors, never clobber concurrent edits."""
    staged = {}

    def stage(path, raw):
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=".forge-", delete=False
        ) as f:
            try:
                f.write(raw)
                f.flush()
                os.fchmod(f.fileno(), path.stat().st_mode & 0o777)
                os.fsync(f.fileno())
            except BaseException:
                Path(f.name).unlink(missing_ok=True)
                raise
            return Path(f.name)

    pending = []
    try:
        for n, new in updates.items():
            path = checked(root, n)
            staged[n] = stage(path, new)
        for n, tmp in staged.items():
            path = checked(root, n)
            if path.read_bytes() != original[n]:
                raise ValueError("Concurrent change to " + n)
            pending.append(n)
            os.replace(tmp, path)
        if any(checked(root, n).read_bytes() != new for n, new in updates.items()):
            raise ValueError("Post-write verification failed")
    except BaseException:
        conflicts = []
        for n in reversed(pending):
            try:
                path = checked(root, n)
                current = path.read_bytes()
                if current == original[n]:
                    continue
                if current != updates[n]:
                    raise ValueError("Concurrent edit")
                tmp = stage(path, original[n])
                try:
                    os.replace(tmp, path)
                finally:
                    tmp.unlink(missing_ok=True)
            except (ValueError, OSError):
                conflicts.append(n)
        if conflicts:
            raise RuntimeError("Rollback needs manual review: " + ", ".join(conflicts))
        raise
    finally:
        for tmp in staged.values():
            tmp.unlink(missing_ok=True)


def apply(root, before, target, tests, context, patch, changes=None, run=None):
    if snapshot(root, target, tests, context) != before:
        raise ValueError("Repository changed during review")
    head, files = before
    if not changes or not set(changes) <= set(targets(target)):
        raise ValueError("Unapproved target")
    expected = "".join(diff(n, files[n], s) for n, s in changes.items())
    if expected != patch:
        raise ValueError("Patch mismatch")
    git(root, "apply", "--check", "--whitespace=nowarn", "-", data=patch.encode())
    post = {n: s.encode() for n, s in changes.items()}
    if run:
        receipt = {"head": head, "after": {n: digest(b) for n, b in post.items()}}
        with (run / "transaction.json").open("x") as out:
            json.dump(receipt, out)
            out.flush()
            os.fsync(out.fileno())
        (run / "rollback.diff").write_text(
            "".join(diff(n, s, files[n]) for n, s in changes.items())
        )
    replace_all(root, {n: files[n].encode() for n in changes}, post)


def undo(root, run, approve):
    """Recover only matching postimages. Original bytes come from Git, never a log."""
    record = json.loads((run / "transaction.json").read_text())
    head = git(root, "rev-parse", "HEAD").decode().strip()
    if head != record["head"] or git(root, "rev-parse", "--show-prefix").strip():
        raise ValueError("Use the original repository root and commit")
    if not 1 <= len(record["after"]) <= 5:
        raise ValueError("Bad receipt")
    current, restore = {}, {}
    for n, sha in record["after"].items():
        path = checked(root, n)
        entry = git(root, "ls-tree", "-z", head, "--", n)
        if not entry.startswith((b"100644 blob ", b"100755 blob ")):
            raise ValueError("Not a tracked file")
        git(root, "diff-index", "--quiet", "--cached", head, "--", n)
        before = git(root, "show", head + ":" + n)
        raw = path.read_bytes()
        if raw == before:
            continue
        if (
            digest(raw) != sha
            or PRIVATE.search(before.decode())
            or PRIVATE.search(raw.decode())
        ):
            raise ValueError("Refusing rollback over changed content")
        current[n], restore[n] = raw, before
    if not restore:
        return "unchanged"
    patch = "".join(
        diff(n, current[n].decode(), b.decode()) for n, b in restore.items()
    )
    from .engine import display

    display(patch)
    if not approve("Roll back all displayed changes"):
        return "declined"
    if git(root, "rev-parse", "HEAD").decode().strip() != head:
        raise ValueError("Branch changed during review")
    git(root, "diff-index", "--quiet", "--cached", head, "--", *restore)
    replace_all(root, current, restore)
    return "rolled back"
