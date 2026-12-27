"""Admit at most one explicitly requested verification example from the current message."""

import re

from pilot.checks import inspect_request

EXAMPLE = re.compile(
    r"^Verify example:[ \t]*\n```(sql|sqlite|python|py|math|schedule)\n([^\x00]*?)\n```[ \t]*$",
    re.MULTILINE,
)
CUES = {
    "sql": "What rows does SQLite return?",
    "sqlite": "What rows does SQLite return?",
    "python": "What is the Python output?",
    "py": "What is the Python output?",
    "math": "Calculate the value.",
    "schedule": "Is this schedule conflict serializable?",
}


def witness(req):
    if (
        req.get("document")
        or (req.get("history") and not req.get("daily_context"))
        or not req.get("verify", True)
    ):
        return None
    question = req["question"]
    matches = list(EXAMPLE.finditer(question))
    if len(matches) != 1:
        return None
    match = matches[0]
    if (
        sum(
            line.lstrip().startswith("```")
            for line in question[: match.start()].splitlines()
        )
        % 2
    ):
        return None
    kind, snippet = match.groups()
    return inspect_request({"question": f"{CUES[kind]}\n```{kind}\n{snippet}\n```"})


CITATION = re.compile(r"\[L([0-9]{1,6})(?:\s*[-–]\s*L?([0-9]{1,6}))?\]")


def citation_note(answer, source_lines):
    """Only check that cited line numbers were available to the model."""
    for first, last in CITATION.findall(answer):
        start = int(first)
        end = int(last or first)
        if (
            end < start
            or end - start + 1 > len(source_lines)
            or any(number not in source_lines for number in range(start, end + 1))
        ):
            return "A cited line is outside the supplied excerpts"
    return ""
