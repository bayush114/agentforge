"""Trace failing tests into a small source window without changing the test copy."""

import re

from .retrieval import IDENT, symbol_map, terms

EXPRESSION = re.compile(
    r"\b[\w$]+(?:\.[\w$]+)*\.(?:filter|some|every|find|includes|has)\([^()\n]{1,76}\)"
    r"|\b[\w$.]+(?:&&[\w$.]+)*\?[\w$.]+:[\w$.]+"
    r"|\b[\w$.]+\.localeCompare\([\w$.]+\)"
)


def expression_hints(editable):
    """Suggest literal anchors only. The full original must still pass normal checks."""
    hints = {}
    for name, code in editable.items():
        tokens = []
        for match in EXPRESSION.finditer(code):
            fragment = match.group()
            if len(fragment) <= 96 and code.count(fragment) == 1:
                tokens.append(fragment)
            if len(tokens) == 5:
                break
        if tokens:
            hints[name] = tokens
    return hints


def trace(files, tests, diagnostic):
    """Use only observed locations, test frames and declared names, never tool output as a path."""
    symbols = symbol_map(files)
    hits = {}
    for n in files:
        # Node emits JS positions. The emitted line is only a hint for TS.
        runtime = n.removesuffix(".ts") + ".js" if n.endswith(".ts") else n
        matches = re.findall(
            r'(?:^|[/ "\'])' + re.escape(runtime) + r'(?::|", line )(\d{1,7})',
            diagnostic,
            re.MULTILINE,
        )
        if matches:
            hits[n] = list(dict.fromkeys(map(int, matches)))[:4]
    tokens = set(IDENT.findall(diagnostic))
    for n in tests:
        lines = files[n].splitlines()
        for i in hits.get(n, []):
            tokens.update(IDENT.findall("\n".join(lines[max(0, i - 3) : i + 1])))
    definitions = []
    for token in sorted(tokens & symbols.keys()):
        for n, line in symbols[token]:
            if n not in tests:
                hits.setdefault(n, []).append(line)
                definitions.append(f"{token} at {n}:{line}")
    return hits, definitions[:8]


def excerpt(source, query, lines, budget):
    """Preserve literal indentation so exact replacements can be checked against full text."""
    if len(source) <= budget:
        return source
    code = source.splitlines(keepends=True)
    keys = terms(query)
    rank = sorted(range(len(code)), key=lambda i: -len(keys & terms(code[i][:1500])))
    selected = set()
    for i in [*(n - 1 for n in lines), *rank[:8], 0]:
        if not 0 <= i < len(code):
            continue
        for j in (
            i,
            *range(i + 1, min(i + 10, len(code))),
            *range(i - 1, max(i - 5, -1), -1),
        ):
            if j not in selected and len(code[j]) + 10 <= budget:
                selected.add(j)
                budget -= len(code[j]) + 10
    parts = []
    prev = -1
    for i in sorted(selected):
        if i != prev + 1:
            parts.append("…\n")
        parts.append(code[i])
        prev = i
    return "".join(parts)


def focus(files, names, tests, task, diagnostic, budget=14500):
    hits, definitions = trace(files, tests, diagnostic)
    ordered = sorted(
        files,
        key=lambda n: (0 if n in names else 1 if n in tests else 2, n not in hits),
    )
    snippets = {}
    for index, n in enumerate(ordered):
        slots = len(ordered) - index
        allowance = min(
            budget, max(500, int(budget / slots * (1.4 if n in names else 1)))
        )
        if n not in names and n not in tests and n not in hits:
            allowance = min(allowance, 1800)
        if allowance < 100:
            break
        snippets[n] = excerpt(
            files[n], task + "\n" + diagnostic[-1000:], hits.get(n, []), allowance
        )
        budget -= len(snippets[n])
    return snippets, definitions


def ensure_visible(raw_edits, shown):
    """Reject guessed substitutions outside the passages provided to the model."""
    edits = raw_edits.get("edits")
    if edits is None:
        edits = [dict(raw_edits, path=next(iter(shown)))]
    for item in edits:
        old = item["old"]
        if not any(old in segment for segment in shown[item["path"]].split("…\n")):
            raise ValueError("Replacement missing from supplied excerpts")
