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

GUIDANCE = (
    "Answer the engineering question directly. For nontrivial claims give the specific input, "
    "source line, trace or calculation that supports them. Separate observed facts from hypotheses. "
    "If evidence cannot distinguish outcomes, state the missing fact and what would resolve it. "
    "For a proposed fix or migration, check it against the failure scenario and give a concrete "
    "regression or rollout check. Follow the requested format and keep the explanation concise."
)


def witness(req):
    if req.get("document") or req.get("history") or not req.get("verify", True):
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
