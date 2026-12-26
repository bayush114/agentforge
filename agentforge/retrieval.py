"""Bounded local search, declaration indexing and source evidence."""

import ast
import math
import re
from collections import defaultdict
from dataclasses import dataclass

IDENT = re.compile(r"[A-Za-z_$][\w$]{1,80}", re.ASCII)
DECL = re.compile(
    r"^\s*(?:(?:export|default|async|public|protected|private|abstract|final|static|sealed)\s+)*(?:function|class|interface|type|enum|const|record)\s+(\w+)"
    r"|^\s*(?:public|private|protected)\s+(?:(?:static|abstract|final|synchronized)\s+)*(?:[\w<>,.?\[\]]+\s+)?(\w+)\s*\("
    r"|^\s*CREATE\s+(?:UNIQUE\s+)?(?:TABLE|INDEX|VIEW|TRIGGER)\s+(?:IF NOT EXISTS\s+)?[^\w]?(\w+)",
    re.IGNORECASE,
)
STOP = {
    "the",
    "what",
    "that",
    "when",
    "and",
    "for",
    "are",
    "how",
    "can",
    "this",
    "from",
    "with",
    "while",
    "both",
    "give",
    "which",
    "why",
    "exact",
    "use",
    "show",
    "does",
    "should",
    "where",
    "its",
    "must",
    "please",
}
CITE = re.compile(
    r"(?<![\w./-])([A-Za-z0-9_./-]+\.\w+):L?(\d{1,8})(?:-L?(\d{1,8}))?(?![\w-])"
)


def terms(text):
    expanded = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    found = set(re.findall(r"[a-z0-9]{3,}", expanded.lower())) - STOP
    keys = set(found)
    for word in found:
        if len(word) > 4:
            if word.endswith("ies"):
                keys.add(word[:-3] + "y")
            if word.endswith("ing"):
                keys.add(word[:-3])
            if word.endswith("s"):
                keys.add(word[:-1])
            if word.endswith("es"):
                keys.add(word[:-2])
    return keys


def declarations(name, code):
    if name.endswith(".py"):
        try:
            tree = ast.parse(code)
        except (SyntaxError, ValueError, RecursionError):
            return
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                yield node.name, node.lineno
            elif isinstance(node, ast.Assign):
                for lhs in node.targets:
                    if isinstance(lhs, ast.Name) and lhs.id.isupper():
                        yield lhs.id, node.lineno
    else:
        for number, line in enumerate(code.splitlines(), 1):
            match = DECL.search(line)
            if match:
                yield next(g for g in match.groups() if g), number


def symbol_map(files):
    result = defaultdict(list)
    for n, code in files.items():
        for symbol, line in declarations(n, code):
            result[symbol].append((n, line))
    return result


def crosslinks(files, symbols):
    """Read-only edges. Never extend the write allowlist via inferred names."""
    graph = defaultdict(set)
    for n, code in files.items():
        for token in set(IDENT.findall(code)):
            matches = symbols.get(token, ())
            if len(matches) == 1 and matches[0][0] != n:
                graph[n].add(matches[0][0])
    return graph


@dataclass(frozen=True)
class Window:
    file: str
    start: int
    lines: tuple
    score: float

    def numbered(self):
        return "\n".join(f"{i}: {s}" for i, s in enumerate(self.lines, self.start))


def search(files, query, links, symbols, changes=None, limit=11500):
    """Rank local passages, follow references twice and spend a single excerpt budget."""
    changes = changes or {}
    keys = terms(query)
    hot = defaultdict(list)
    for n, patch in changes.items():
        hot[n] = [int(i) for i in re.findall(r"^@@ [^ ]+ \+(\d+)", patch, re.MULTILINE)]
    anchors = defaultdict(set)
    for name, places in symbols.items():
        if name.casefold() in query.casefold() and len(name) > 2:
            for n, i in places:
                anchors[n].add(i)
    passages = []
    freq = defaultdict(int)
    for n, code in files.items():
        lines = code.splitlines()
        start = 0
        while start < len(lines):
            end = start
            length = 0
            while end < len(lines) and end - start < 18 and length < 1050:
                length += len(lines[end]) + 1
                end += 1
            snippet = tuple(s[:1200] for s in lines[start:end])
            relevant = terms("\n".join(snippet)) & keys
            for word in relevant:
                freq[word] += 1
            passages.append((n, start + 1, snippet, relevant))
            start = end
    candidates = []
    for n, start, lines, relevant in passages:
        stop = start + len(lines)
        score = sum(
            1 + math.log((len(passages) + 1) / (1 + freq[w])) for w in sorted(relevant)
        )
        score += 2 * len(keys & terms(n)) + 12 * (n in query)
        score += 12 * any(start <= i < stop for i in anchors[n])
        score += 50 * any(start - 4 <= i <= stop for i in hot[n])
        candidates.append(Window(n, start, lines, score))
    candidates.sort(key=lambda p: (-p.score, p.file, p.start))
    chosen = []
    used = set()

    def add(p):
        nonlocal limit
        key = (p.file, p.start)
        if key in used or len(chosen) >= 12:
            return
        size = len(p.numbered()) + len(p.file) + 16
        if size <= limit:
            chosen.append(p)
            used.add(key)
            limit -= size

    for p in candidates[:4]:
        if p.score > 0:
            add(p)
    # Treat symbols from selected passages as a second query. Prefer actual
    # definitions over incidental mentions. Each hop has a hard fan-out limit.
    frontier = chosen[:]
    for _ in range(2):
        tokens = set(IDENT.findall("\n".join("\n".join(p.lines) for p in frontier)))
        definitions = {
            entry
            for t in tokens
            for entry in symbols.get(t, ())
            if len(symbols[t]) <= 3
        }
        neighbors = {n for p in frontier for n in links.get(p.file, ())}
        extra = []
        for p in candidates:
            if (p.file, p.start) in used:
                continue
            hit = any(
                (p.file, i) in definitions
                for i in range(p.start, p.start + len(p.lines))
            )
            if hit or p.file in neighbors:
                extra.append((p.score + 8 * hit + 2 * (p.file in neighbors), p))
        frontier = []
        for _, p in sorted(extra, key=lambda item: -item[0])[:2]:
            add(p)
            frontier.append(p)
        if not frontier:
            break
    for p in candidates:
        if p.score > 0 or not chosen:
            add(p)
    result = {}
    for p in sorted(chosen, key=lambda p: p.start):
        if p.file not in result:
            result[p.file] = ""
        result[p.file] += p.numbered() + "\n"
    return result


INDEX = re.compile(
    r"^\s*CREATE\s+(?P<unique>UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?"
    r"(?P<index>[\x60\"\[]?\w+[\x60\"\]]?)\s+ON\s+",
    re.IGNORECASE,
)


def index_evidence(excerpts):
    """Classify visible, single-line index declarations, never infer the deployed schema."""
    for path, text in excerpts.items():
        if not path.endswith(".sql"):
            continue
        for row in text.splitlines():
            number, _, code = row.partition(": ")
            declaration = INDEX.match(code)
            if not number.isdigit() or not declaration:
                continue
            if declaration["unique"]:
                fact = "declares UNIQUE. Check its columns and any predicate."
            else:
                fact = "is a plain non-unique index. It permits duplicates by itself."
            yield f"[{path}:{number}] {declaration['index']} {fact}"


def trace_points(query, excerpts):
    """Highlight literal identifiers and control flow in already visible code."""
    exact = {t for t in IDENT.findall(query) if "_" in t or re.search("[a-z][A-Z]", t)}
    keys = terms(query)
    candidates = []
    for path, text in excerpts.items():
        for row in text.splitlines():
            number, sep, code = row.partition(": ")
            if not sep or not number.isdigit():
                continue
            literal = bool(exact.intersection(IDENT.findall(code)))
            control = re.search(
                r"\b(while|catch|except|finally|setInterval|setTimeout|retry)\b", code
            )
            if literal or control:
                priority = (
                    10 * literal
                    + 3 * bool(control)
                    + 4 * bool(re.search(r"\bwhile\b", code))
                    + min(3, len(keys & terms(code)))
                )
                candidates.append((-priority, path, int(number), code.strip()[:165]))
    top = sorted(candidates)[:7]
    return [
        f"[{path}:{line}] {code}"
        for _, path, line, code in sorted(top, key=lambda x: x[1:3])
    ]


def citations(response, files, excerpts):
    """Check location and visibility only. A matching line does not prove a claim."""
    verified = {}
    missing = []
    for name, first, last in CITE.findall(response):
        lo = int(first)
        hi = int(last or first)
        key = f"{name}:{first}" + ("-" + last if last else "")
        shown = excerpts.get(name, "")
        actual = files.get(name, "").splitlines()
        if (
            not 1 <= lo <= hi <= len(actual)
            or hi - lo > 40
            or any(
                f"{i}: {actual[i - 1][:1200]}" not in shown.splitlines()
                for i in range(lo, hi + 1)
            )
        ):
            missing.append(key)
        else:
            verified[key] = actual[lo - 1].strip()[:145]
    return verified, missing
