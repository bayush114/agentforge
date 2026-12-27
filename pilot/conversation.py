"""Conversation-local retrieval. Saved assistant prose never selects new sources."""

import re

from agentforge import retrieval

PATH = re.compile(
    r"(?:[A-Za-z0-9_][A-Za-z0-9_-]*/)*[A-Za-z0-9_][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*\.(?:py|ts|tsx|js|jsx|swift|java|go|rs|sql|md)"
)
PRIVATE = re.compile(
    r"secret|credential|password|private_key|access_token|api_key|-----BEGIN .* KEY|gh[pousr]_|sk-[a-z0-9]{18}",
    re.IGNORECASE,
)
EXCLUDED = frozenset(
    {
        "node_modules",
        "vendor",
        "build",
        "dist",
        "coverage",
        "target",
        "__pycache__",
        "site-packages",
        "fixtures-private",
    }
)
FOLLOWUP = re.compile(
    r"\b(?:that|this|previous|earlier|your (?:fix|example)|it|instead|the same|those)\b",
    re.IGNORECASE,
)
STYLES = {
    "Guided": "Explain the mechanism step by step. Use a small example when useful and end with one way to check understanding.",
    "Concise": "Lead with the practical conclusion. Give concise evidence and a concrete next check.",
}


def is_followup(question):
    return len(question) <= 540 and bool(
        FOLLOWUP.search(question)
        or re.match(
            r"^\s*(?:why\??\s*$|why not\b|how so\b|what next\b|how about\b|can you elaborate\b)",
            question,
            re.IGNORECASE,
        )
    )


def query(req):
    question = req["question"]
    if not req.get("daily_context") or not is_followup(question):
        return question
    # The newest user-selected topic is a better seed than anything invented
    # in an assistant answer. Preserve the current question verbatim in prompts.
    previous = [
        pair[0][:700]
        for pair in reversed(req.get("history", [])[-6:])
        if isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], str)
    ]
    if not previous:
        return question
    latest = previous[0]
    anchor = next((item for item in previous[1:] if not is_followup(item)), "")
    context = [latest, anchor] if is_followup(latest) and anchor else [latest]
    return "\n".join([question, *context])


def files(req):
    data = req.get("repository", {})
    if not isinstance(data, dict) or len(data) > 32:
        raise ValueError("Repository context is invalid.")
    total = 0
    folded = set()
    for name, text in data.items():
        if (
            len(name) > 200
            or not PATH.fullmatch(name)
            or PRIVATE.search(name)
            or name.casefold() in folded
            or EXCLUDED.intersection(p.casefold() for p in name.split("/"))
            or not isinstance(text, str)
            or "\0" in text
            or PRIVATE.search(text)
        ):
            raise ValueError("Repository context contains a blocked file.")
        folded.add(name.casefold())
        size = len(text.encode("utf-8"))
        total += size
        if size > 24576 or total > 163840:
            raise ValueError("Repository context exceeds the snapshot limit.")
    return data


def excerpts(data, search_text, budget):
    if not data or budget < 160:
        return "", {}
    keys = retrieval.terms(search_text)
    if not re.search(
        r"\b(?:repo|repository|codebase|project|files|architecture)\b",
        search_text,
        re.IGNORECASE,
    ) and not any(
        keys & (retrieval.terms(name) | retrieval.terms(text))
        for name, text in data.items()
    ):
        return "", {}
    symbols = retrieval.symbol_map(data)
    links = retrieval.crosslinks(data, symbols)
    found = retrieval.search(
        data, search_text, links, symbols, limit=max(0, budget - 360)
    )
    text = "\n\n".join(f"{name}\n" + body.rstrip() for name, body in found.items())
    observations = list(retrieval.index_evidence(found))[:2]
    if observations:
        text += "\n\nLocal index observations:\n" + "\n".join(observations)
    return text, found


def audit(answer, data, found):
    _, missing = retrieval.citations(
        answer.translate(str.maketrans({"‑": "-", "–": "-"})), data, found
    )
    return (
        "A repository citation is outside the supplied snapshot excerpts"
        if missing
        else ""
    )
