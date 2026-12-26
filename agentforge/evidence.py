"""Focus data-flow questions on actual mutations in the already screened excerpts."""

import ast
import re
import textwrap
from collections import defaultdict

from .retrieval import IDENT, terms

CONFLICT = re.compile(
    r"\bON\s+CONFLICT\b|\.on_conflict_do_(?:nothing|update)\(", re.IGNORECASE
)
WRITE_QUERY = re.compile(
    r"\b(?:conflicts?|duplicate\w*|duplication|upserts?|idempoten\w*|retries|retry|inserts?|writes?|replay\w*)\b",
    re.IGNORECASE,
)
WRITE_STEP = re.compile(
    r"\b(?:if|where|returning|throw)\b|\.(?:filter|update|values)\(", re.IGNORECASE
)


def numbered(text):
    for row in text.splitlines():
        number, sep, code = row.partition(": ")
        if sep and number.isascii() and number.isdigit() and len(number) < 9:
            yield int(number), code


def write_path(query, excerpts):
    """Select nearby predicates, assignments and callers. Never infer an unseen value."""
    if not WRITE_QUERY.search(query):
        return None
    tables = {path: dict(numbered(code)) for path, code in excerpts.items()}
    sites = [
        (path, i)
        for path, rows in tables.items()
        for i, s in rows.items()
        if CONFLICT.search(s)
    ]
    if not sites:
        return None
    identifiers = {
        t for t in IDENT.findall(query) if "_" in t or re.search("[a-z][A-Z]", t)
    }
    roots = {
        w[:7]
        for w in terms(query)
        if len(w) >= 7
        and w
        not in {
            "include",
            "includes",
            "explain",
            "exactly",
            "operation",
            "regression",
            "changes",
        }
    }
    selected = defaultdict(set)

    def include(path, start, end):
        selected[path].update(i for i in tables[path] if start <= i <= end)

    for path, i in sites:
        include(path, i - 20, i + 16)
    for path, rows in tables.items():
        for i, code in rows.items():
            if identifiers.intersection(IDENT.findall(code)):
                include(path, i - 5, i + 6)
            elif not identifiers and any(w[:7] in roots for w in terms(code)):
                include(path, i - 10, i + 7)
    # Do not omit explicitly requested files even when another layer owns the write.
    for path, rows in tables.items():
        if path in query:
            selected[path].update(rows)
    notes = []
    focused = {}
    for path, numbers in selected.items():
        lines = []
        for i in sorted(numbers):
            code = tables[path][i]
            lines.append(f"{i}: {code}\n")
            literal = identifiers.intersection(IDENT.findall(code))
            operation = any(w[:7] in roots for w in terms(code))
            predicate = re.search(
                r"\.(?:every|some|includes|isArray|filter|update)\(", code
            )
            if (
                CONFLICT.search(code)
                or WRITE_STEP.search(code)
                or literal
                or operation
                or predicate
            ):
                priority = (
                    0
                    if CONFLICT.search(code)
                    else 1
                    if literal or predicate
                    else 2
                    if operation
                    else 3
                )
                notes.append((priority, path, i, code.strip()[:230]))
        focused[path] = "".join(lines)
    return focused, [
        f"[{path}:{i}] {statement}" for _, path, i, statement in sorted(notes)[:10]
    ]


SKIP = re.compile(
    r"\bON\s+CONFLICT\s*\(([\w\s,.\"]{1,160})\)\s+DO\s+NOTHING\b"
    r"|\.on_conflict_do_nothing\(\s*index_elements\s*=\s*\[([\w\s,.]{1,160})\]\s*\)",
    re.IGNORECASE,
)


def conflict_notes(excerpts):
    """Summarize only explicit conflict targets. This does not inspect a live schema."""
    for path, text in excerpts.items():
        for i, line in numbered(text):
            match = SKIP.search(line)
            if match and not line.lstrip().startswith(("#", "//", "--")):
                target = match[1] or match[2]
                yield (
                    f"[{path}:{i}] On conflict ({target}), the insert skips this row. "
                    "It neither overwrites the existing row nor returns it via RETURNING. "
                    "Check any later writes separately."
                )


def guarded_updates(excerpts):
    """Extract complete Python if/filter/update fragments, never execute source."""
    for path, code in excerpts.items():
        if not path.endswith(".py"):
            continue
        rows = dict(numbered(code))
        for start, line in rows.items():
            if not line.lstrip().startswith("if "):
                continue
            block = []
            for i in range(start, start + 12):
                if i not in rows:
                    break
                block.append(rows[i])
                if ".update(" not in rows[i]:
                    continue
                try:
                    tree = ast.parse(textwrap.dedent("\n".join(block)))
                except (SyntaxError, ValueError, RecursionError):
                    break
                if len(tree.body) != 1 or not isinstance(tree.body[0], ast.If):
                    break
                branch = tree.body[0]
                for expr in branch.body:
                    if not isinstance(expr, ast.Expr) or not isinstance(
                        expr.value, ast.Call
                    ):
                        continue
                    call = expr.value
                    if (
                        not isinstance(call.func, ast.Attribute)
                        or call.func.attr != "update"
                    ):
                        continue
                    source = call.func.value
                    if not (
                        isinstance(source, ast.Call)
                        and isinstance(source.func, ast.Attribute)
                        and source.func.attr == "filter"
                        and call.args
                        and isinstance(call.args[0], ast.Dict)
                    ):
                        continue
                    try:
                        guard = ast.unparse(branch.test)
                        predicates = " AND ".join(
                            ast.unparse(arg) for arg in source.args
                        )
                        assignment = ast.unparse(call.args[0])
                    except RecursionError:
                        continue
                    if len(guard + predicates + assignment) < 500:
                        yield f"[{path}:{start}-{i}] Conditional update. Branch: {guard}. Row filter: {predicates}. Assignments: {assignment}."
                break


def show_gaps(excerpt):
    """Avoid splicing two disjoint regions into an apparent continuous function."""
    before, sep, patch = excerpt.partition("\nWorking diff:\n")
    lines = []
    previous = None
    for row in before.splitlines(keepends=True):
        match = re.match(r"^(\d{1,8}): ", row)
        if match:
            current = int(match[1])
            if previous is not None and previous + 1 != current:
                lines.append("... omitted lines ...\n")
            previous = current
        lines.append(row)
    return "".join(lines) + sep + patch
