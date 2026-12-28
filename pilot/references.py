"""Rank a small bundled reference collection without network, embeddings or model calls."""

import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from agentforge.retrieval import terms

PACK = Path(__file__).with_name("reference_notes.json")
REFERENCE = re.compile(
    r"\[([a-z][a-z0-9-]{1,30}):L([0-9]{1,5})(?:\s*[-–]\s*L?([0-9]{1,5}))?\]"
)
DASHES = str.maketrans({char: "-" for char in "‐‑‒–—−"})
GENERIC = {
    "help",
    "check",
    "work",
    "file",
    "state",
    "value",
    "result",
    "change",
    "make",
    "one",
    "app",
    "system",
    "service",
    "explain",
    "example",
    "need",
    "reference",
    "sources",
}
FAMILIES = {
    "PostgreSQL": r"\bpostgres(?:ql)?\b",
    "SQLite": r"\bsqlite\b",
    "Python": r"\b(?:python|asyncio)\b",
    "Java": r"\b(?:java|completablefuture)\b",
    "HTTP": r"\bhttp\b",
    "TypeScript": r"\b(?:typescript|tsconfig)\b",
    "Node.js": r"\b(?:node\.js|nodejs)\b",
    "Git": r"\bgit\b",
    "GitHub Actions": r"\bgithub actions\b",
}

VERSION_HINTS = {
    "PostgreSQL": (r"\bpostgres(?:ql)?\s+v?(\d{1,2})(?:\.(\d{1,2}))?\b", False),
    "Python": (r"\bpython\s+v?(\d{1,2})(?:\.(\d{1,2}))?\b", True),
    "Node.js": (r"\b(?:node\.js|nodejs|node)\s+v?(\d{1,2})(?:\.(\d{1,2}))?\b", False),
    "Java": (r"\bjava(?:\s+se)?\s+v?(\d{1,2})(?:\.(\d{1,2}))?\b", False),
}


def compatible_version(scope, query):
    for family, (pattern, compare_minor) in VERSION_HINTS.items():
        if scope.startswith(family + " "):
            supported = re.search(r"(\d{1,2})(?:\.(\d{1,2}))?", scope)
            requested = re.findall(pattern, query, re.IGNORECASE)
            if supported and requested:
                major, minor = supported.groups()
                return any(
                    req_major == major
                    and (not compare_minor or not req_minor or req_minor == minor)
                    for req_major, req_minor in requested
                )
    return True


def keywords(text):
    found = terms(text) - GENERIC
    return {word for word in found if not word.isdecimal() or word in {"40001", "412"}}


@lru_cache(maxsize=1)
def index():
    records = json.loads(PACK.read_text(encoding="utf-8"))
    entries = []
    counts = Counter()
    for row in records:
        labels = keywords(row["title"] + " " + row["keywords"])
        nearby = keywords(" ".join(row["facts"])) - labels
        entries.append((row, labels, nearby))
        counts.update(labels | nearby)
    return entries, counts


def search(query, *, code=""):
    query_terms = keywords(query[:20000])
    entries, counts = index()
    scopes = [
        family
        for family, pattern in FAMILIES.items()
        if re.search(pattern, query, re.IGNORECASE)
    ]
    if not query_terms:
        return []
    code_terms = keywords(code[:1600]) if scopes else set()
    results = []
    for row, labels, nearby in entries:
        if not compatible_version(row["scope"], query):
            continue
        if scopes and not any(
            row["scope"] == family or row["scope"].startswith(family + " ")
            for family in scopes
        ):
            continue
        exact = query_terms & labels
        matched = query_terms & (labels | nearby)
        distinctive = {word for word in exact if counts[word] == 1 and len(word) >= 6}
        # A platform name alone cannot support a recommendation.
        scope_terms = keywords(row["scope"])
        matched_topic = matched - scope_terms
        if not exact or not matched_topic or (len(matched) < 2 and not distinctive):
            # Source text may identify an API within the user's named platform.
            # It cannot supply a platform or override a requested version.
            inferred = (code_terms & labels) - scope_terms
            if len(inferred) < 2:
                continue
            exact = matched = inferred
        rank = sum(
            math.log1p(len(entries) / counts[word]) * (2.0 if word in exact else 0.7)
            for word in matched
        )
        results.append((rank, row))
    results.sort(key=lambda item: (-item[0], item[1]["id"]))
    floor = max(0, results[0][0] * 0.57) if results else 0
    return [row for rank, row in results[:3] if rank >= floor]


def excerpt(hits, budget):
    chunks = []
    shown = {}
    for row in hits:
        name = row["id"]
        header = f"{row['title']} ({row['scope']})\n"
        lines = [f"[{name}:L{i}] {fact}" for i, fact in enumerate(row["facts"], 1)]
        group = header + "\n".join(lines)
        if len(group) + 2 <= budget:
            budget -= len(group) + 2
            chunks.append(group)
            shown[name] = row
    return "\n\n".join(chunks), shown


def receipt(shown):
    return "\n\n".join(
        excerpt([row], 10000)[0] + "\nSource: " + row["url"] for row in shown.values()
    )


def audit(answer, shown):
    for name, first, last in REFERENCE.findall(answer.translate(DASHES)):
        count = len(shown.get(name, {}).get("facts", ()))
        if not 1 <= int(first) <= int(last or first) <= count:
            return "A reference citation is outside the supplied notes"
    return ""
