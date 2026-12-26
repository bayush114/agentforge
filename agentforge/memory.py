"""Explicit, local per-checkout notes and one user-authored checkpoint."""

import json
import os
import re
import tempfile
from pathlib import Path

from .workspace import PRIVATE, digest, git

SENSITIVE = re.compile(
    r"(?i)(?:bearer\s+|https?://\S+@|[\w.+-]+@[\w.-]+\.\w+|(?:token|authorization|passwd)\s*[:=]|[A-Za-z0-9_+/=-]{36,})"
)


def clean(text):
    if (
        not isinstance(text, str)
        or not text.strip()
        or len(text) > 800
        or not text.isprintable()
        or PRIVATE.search(text)
        or SENSITIVE.search(text)
    ):
        raise ValueError(
            "Use a short plain-language note without identifiers or sensitive data"
        )
    return text.strip()


class Memory:
    def __init__(self, root, base=None):
        self.root = root.resolve()
        folder = base or Path.home() / ".agentforge" / "projects"
        identity = self.root.stat()
        key = os.fsencode(self.root) + f":{identity.st_dev}:{identity.st_ino}".encode()
        self.path = folder / (digest(key) + ".json")
        self.notes = []
        self.saved = None
        self.enabled = False
        if self.path.is_symlink() or folder.is_symlink():
            raise ValueError("Refusing linked memory storage")
        if self.path.exists():
            self.guard()
            info = self.path.stat()
            if (
                info.st_uid != os.getuid()
                or info.st_mode & 0o077
                or info.st_size > 65000
                or info.st_nlink != 1
            ):
                raise ValueError("Unsafe memory file")
            state = json.loads(self.path.read_text())
            if not isinstance(state, dict) or state.get("version") != 1:
                raise ValueError("Unknown memory format")
            self.enabled = state.get("enabled") is True
            notes = state.get("notes")
            if not isinstance(notes, list) or len(notes) > 6:
                raise ValueError("Invalid project notes")
            self.notes = [clean(x) for x in notes]
            saved = state.get("saved")
            if saved:
                if not isinstance(saved, dict) or not re.fullmatch(
                    "[a-f0-9]{40,64}", str(saved.get("head"))
                ):
                    raise ValueError("Invalid checkpoint")
                self.saved = {
                    "head": saved["head"],
                    "task": clean(saved.get("task")),
                    "next": clean(saved.get("next")),
                }

    def guard(self):
        folder = self.path.parent
        if (
            folder.resolve() != folder
            or folder.stat().st_uid != os.getuid()
            or folder.stat().st_mode & 0o077
        ):
            raise ValueError("Memory requires a private owned directory")

    def head(self):
        if git(self.root, "rev-parse", "--show-prefix").strip():
            raise ValueError("Use the project root")
        return git(self.root, "rev-parse", "HEAD").decode().strip()

    def persist(self):
        folder = self.path.parent
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.guard()
        with tempfile.NamedTemporaryFile("w", dir=folder, delete=False) as f:
            temp = Path(f.name)
            try:
                json.dump(
                    {
                        "version": 1,
                        "enabled": self.enabled,
                        "notes": self.notes,
                        "saved": self.saved,
                    },
                    f,
                )
                f.flush()
                os.fsync(f.fileno())
                os.replace(temp, self.path)
            finally:
                temp.unlink(missing_ok=True)

    def switch(self, enabled):
        if enabled:
            self.head()
        if not enabled and not self.path.exists():
            self.enabled = False
            return
        previous = self.enabled
        self.enabled = enabled
        try:
            self.persist()
        except BaseException:
            self.enabled = previous
            raise

    def require_enabled(self):
        if not self.enabled:
            raise ValueError("Project memory is off. Enable with /memory on")

    def remember(self, note):
        self.require_enabled()
        if len(self.notes) >= 6:
            raise ValueError("Six notes saved. Use /forget to clear them.")
        self.notes.append(clean(note))
        try:
            self.persist()
        except BaseException:
            self.notes.pop()
            raise

    def checkpoint(self, task, next_step):
        self.require_enabled()
        previous = self.saved
        self.saved = {
            "head": self.head(),
            "task": clean(task),
            "next": clean(next_step),
        }
        try:
            self.persist()
        except BaseException:
            self.saved = previous
            raise

    def resume(self):
        self.require_enabled()
        if not self.saved:
            raise ValueError("No saved checkpoint")
        if self.head() != self.saved["head"]:
            raise ValueError(
                "HEAD changed. Inspect /memory show and start a fresh task."
            )
        return self.saved.copy()

    def erase(self):
        if self.path.exists():
            self.guard()
            self.path.unlink()
        self.notes.clear()
        self.enabled = False
        self.saved = None
