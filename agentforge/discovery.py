"""A bounded index of tracked source. No imports or repository commands executed."""

import ast
import posixpath
import re
from pathlib import Path

from .workspace import PRIVATE, SAFE, diff, git, is_test

EXCLUDE = {"node_modules", "vendor", "dist", "build", "coverage", "venv", "generated"}
STOP = {
    "py",
    "ts",
    "md",
    "src",
    "lib",
    "the",
    "of",
    "for",
    "and",
    "with",
    "how",
    "what",
    "this",
    "is",
    "a",
    "an",
    "it",
    "on",
    "or",
    "to",
    "in",
    "test",
    "tests",
    "from",
    "fix",
    "my",
    "change",
    "use",
    "when",
    "why",
    "are",
    "does",
    "can",
    "should",
    "please",
}
DOC = re.compile(r"(?:[\w-]+/)*[\w-]+\.md", re.ASCII)


def words(text):
    return (
        set(
            re.findall("[a-z0-9]{2,}", re.sub("([a-z])([A-Z])", r"\1 \2", text).lower())
        )
        - STOP
    )


def imports(name, code):
    folder = posixpath.dirname(name)
    if name.endswith(".py"):
        try:
            tree = ast.parse(code)
        except (SyntaxError, RecursionError, ValueError):
            return
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [m.name for m in node.names]
                base = ""
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                modules = [mod] + [(mod + "." + m.name).strip(".") for m in node.names]
                base = (
                    posixpath.join(folder, *[".."] * (node.level - 1))
                    if node.level
                    else ""
                )
            else:
                continue
            for module in modules:
                if module:
                    file = posixpath.normpath(
                        posixpath.join(base, module.replace(".", "/"))
                    )
                    for prefix in ("", "src/"):
                        yield prefix + file + ".py"
                        yield prefix + file + "/__init__.py"
    if name.endswith(".ts"):
        for ref in re.findall(
            r"""(?:from\s*|import\s*(?:\(\s*)?)['"](\.[^'"]+)['"]""", code
        ):
            stem = (
                posixpath.normpath(posixpath.join(folder, ref))
                .removesuffix(".js")
                .removesuffix(".ts")
            )
            yield stem + ".ts"
            yield stem + "/index.ts"


class Catalog:
    def __init__(self, root):
        self.root = root.resolve()
        if git(self.root, "rev-parse", "--show-prefix").strip():
            raise ValueError("Select a repository root")
        self.files = {}
        self.truncated = False
        remaining = 12_000_000
        for row in git(self.root, "ls-files", "--stage", "-z").split(b"\0"):
            if not row.startswith((b"100644 ", b"100755 ")):
                continue
            name = row.split(b"\t", 1)[1].decode(errors="replace")
            if (
                not (SAFE.fullmatch(name) or DOC.fullmatch(name))
                or PRIVATE.search(name)
                or EXCLUDE.intersection(Path(name).parts)
                or name.endswith(".d.ts")
            ):
                continue
            path = self.root / name
            try:
                if (
                    path.resolve() != path
                    or not path.is_file()
                    or path.stat().st_nlink != 1
                    or path.stat().st_size > 128000
                ):
                    continue
                data = path.read_bytes()
                code = data.decode()
            except (OSError, UnicodeError, RuntimeError):
                continue
            if "\0" in code or PRIVATE.search(code):
                continue
            if len(data) > remaining or len(self.files) >= 1500:
                self.truncated = True
                break
            remaining -= len(data)
            self.files[name] = code
        self.links = {
            n: set(imports(n, c)).intersection(self.files) - {n}
            for n, c in self.files.items()
        }

    def find(self, query):
        if not query.strip():
            raise ValueError("Provide literal search text")
        for name, code in self.files.items():
            for i, line in enumerate(code.splitlines(), 1):
                if query.casefold() in line.casefold():
                    yield f"{name}:{i}: {line[:220]}"

    def rank(self, task):
        keys = words(task)
        scores = {}
        for name, code in self.files.items():
            scores[name] = (
                40 * (name in task)
                + 8 * len(keys & words(name))
                + len(keys & words(code[:32000]))
            )
        return sorted(scores, key=lambda n: (-scores[n], n))

    def select(self, task):
        rank = self.rank(task)
        source = [n for n in rank if SAFE.fullmatch(n) and not is_test(n)]
        if not source:
            raise ValueError("No eligible tracked sources")
        first = source[0]
        suffix = Path(first).suffix
        source = [n for n in source if n.endswith(suffix)]
        tests = [
            n
            for n in rank
            if n.endswith(suffix) and is_test(n) and Path(n).name != "conftest.py"
        ]
        focus = [n for n in source if n in task or words(n) & words(task)][:4] or [
            first
        ]
        links = set(focus).union(*(self.links[n] for n in focus))
        tests = [
            n
            for n in tests
            if self.links[n] & links or words(n) & words(task + " " + first)
        ][:3]
        if not tests:
            raise ValueError(
                "No related tests found. Use /find and explicit run flags."
            )
        relevant = links.union(*(self.links[n] for n in tests))
        sources = list(
            dict.fromkeys(
                focus
                + [n for n in source if n in relevant and not n.endswith("__init__.py")]
            )
        )[:5]
        context = set()
        frontier = set(sources + tests)
        while frontier:
            adjacent = (
                set().union(*(self.links[n] for n in frontier))
                - set(sources + tests)
                - context
            )
            context.update(adjacent)
            frontier = adjacent
        # Place dependencies before their callers, tolerating cycles.
        ordered = []
        seen = set()

        def visit(n):
            if n in seen:
                return
            seen.add(n)
            for child in sorted(self.links[n].intersection(sources)):
                visit(child)
            ordered.append(n)

        for n in sources:
            visit(n)
        return ordered, tests, sorted(context)

    def ownership(self, sources):
        index = []
        for n in sources:
            code = self.files[n]
            if n.endswith(".py"):
                try:
                    names = [
                        item.name
                        for item in ast.parse(code).body
                        if isinstance(
                            item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                        )
                    ]
                except (ValueError, SyntaxError, RecursionError):
                    names = []
            else:
                names = re.findall(
                    r"\bexport\s+(?:async\s+)?(?:function|class|const)\s+(\w+)", code
                )
            index.append(n + " defines " + ", ".join(names[:6]) if names else n)
        return ". ".join(index)[:650]

    def review(self):
        result = {}
        for row in git(self.root, "ls-tree", "-r", "-l", "-z", "HEAD").split(b"\0"):
            if not row.startswith((b"100644 ", b"100755 ")):
                continue
            meta, path = row.split(b"\t", 1)
            name = path.decode(errors="replace")
            if name not in self.files or int(meta.split()[-1]) > 128000:
                continue
            # Compare raw bytes without invoking Git's external filters.
            import hashlib

            content = self.files[name].encode()
            oid = meta.split()[2]
            actual = hashlib.new(
                "sha1" if len(oid) == 40 else "sha256",
                b"blob %d\0" % len(content) + content,
            ).hexdigest()
            if actual == oid.decode():
                continue
            original = git(self.root, "cat-file", "blob", oid.decode()).decode(
                errors="replace"
            )
            if not PRIVATE.search(original) and "\0" not in original:
                result[name] = diff(name, original, self.files[name])
        return result

    def context(self, task, mode):
        if mode == "review":
            changed = self.review()
            if changed:
                return {
                    k: v[:3500] for k, v in list(changed.items())[:4]
                }, "working changes against HEAD"
        ranked = self.rank(task)
        selected = {}
        budget = 14500
        for n in dict.fromkeys(
            ranked[:2] + [x for k in ranked[:2] for x in sorted(self.links[k])] + ranked
        ):
            lines = self.files[n].splitlines()
            keys = words(task)
            start = max(
                0,
                max(
                    range(len(lines)),
                    key=lambda i: len(keys & words(lines[i])),
                    default=0,
                )
                - 6,
            )
            snippet = "\n".join(
                f"{i + 1}: {line}" for i, line in enumerate(lines) if i >= start
            )[: min(3400, budget)]
            if snippet:
                selected[n] = snippet
                budget -= len(snippet)
            if budget < 300 or len(selected) == 8:
                break
        return selected, "selected working-tree excerpts"
