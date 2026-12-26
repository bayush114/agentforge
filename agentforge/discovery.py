"""A bounded index of tracked source. No imports or repository commands executed."""

import ast
import posixpath
import re
from pathlib import Path

from .retrieval import crosslinks, search, symbol_map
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
DOC = re.compile(
    r"(?:[\w-]+/)*[\w-]+(?:\.[\w-]+)*\.(?:md|java|sql|tsx|jsx|js|mts)", re.ASCII
)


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
    if name.endswith((".ts", ".tsx", ".js", ".jsx", ".mts")):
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
            yield stem + ".tsx"
            yield stem + ".js"


class Catalog:
    def __init__(self, root, query=""):
        self.root = root.resolve()
        if git(self.root, "rev-parse", "--show-prefix").strip():
            raise ValueError("Select a repository root")
        self.files = {}
        self.truncated = False
        self.filtered = 0
        remaining = 12_000_000
        paths = git(self.root, "ls-files", "--stage", "-z").split(b"\0")
        if query:
            keys = words(query)
            paths.sort(
                key=lambda row: (
                    -len(keys & words(row.split(b"\t")[-1].decode(errors="ignore")))
                )
            )
        for row in paths:
            if not row.startswith((b"100644 ", b"100755 ")):
                continue
            name = row.split(b"\t", 1)[1].decode(errors="replace")
            if (
                not (SAFE.fullmatch(name) or DOC.fullmatch(name))
                or EXCLUDE.intersection(Path(name).parts)
                or name.endswith(".d.ts")
            ):
                continue
            if PRIVATE.search(name):
                self.filtered += 1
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
            if PRIVATE.search(code):
                self.filtered += 1
                continue
            if "\0" in code:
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

        self.symbols = symbol_map(self.files)
        self.references = crosslinks(self.files, self.symbols)

    def limitations(self):
        if self.filtered:
            yield f"Privacy filter omitted {self.filtered} candidate files. Matches can include harmless references."
        if self.truncated:
            yield "Index limited by size."

    def definitions(self, query):
        for name, places in sorted(self.symbols.items()):
            if query.casefold() in name.casefold():
                for path, line in places:
                    yield f"{path}:{line}  {name}"

    def dependencies(self, query):
        # Token overlaps are useful retrieval hints but poor evidence of imports.
        graph = {
            n: {
                other
                for other in self.references[n]
                if other.endswith((".java", ".sql"))
            }
            if n.endswith((".java", ".sql"))
            else self.links[n]
            for n in self.files
        }
        for n in self.files:
            if query.lower() in n.lower():
                forward = ", ".join(sorted(graph[n])) or "none"
                reverse = (
                    ", ".join(sorted(k for k, v in graph.items() if n in v)) or "none"
                )
                kind = "symbol hints" if n.endswith((".java", ".sql")) else "imports"
                yield f"{n} ({kind})  uses {forward}  referenced by {reverse}"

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
        focus = [
            n
            for n in source
            if n in task or (len(self.files[n]) < 18000 and words(n) & words(task))
        ][:4] or [first]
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
                + [
                    n
                    for n in source
                    if n in relevant
                    and len(self.files[n]) < 18000
                    and not n.endswith("__init__.py")
                ]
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

    def context(self, task, mode, budget=11500):
        changes = self.review() if mode == "review" else {}
        scope = (
            "working changes against HEAD"
            if changes
            else "selected working-tree excerpts"
        )
        patches = {k: v[: min(1800, budget // 6)] for k, v in list(changes.items())[:3]}
        links = {n: self.links[n] | self.references[n] for n in self.files}
        for n, targets in list(links.items()):
            for other in self.links[n]:
                links[other].add(n)
        result = search(
            self.files,
            task,
            links,
            self.symbols,
            patches,
            budget - sum(map(len, patches.values())),
        )
        for n, patch in patches.items():
            result[n] = result.get(n, "") + "\nWorking diff:\n" + patch
        return result, scope
