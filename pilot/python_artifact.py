"""Extract and check explicit restrictions on a fenced Python deliverable."""

import ast
import re
from dataclasses import dataclass

FENCE = re.compile(r"\s*```(?:python|py)[ \t]*\n(.+?)\n```\s*", re.IGNORECASE | re.DOTALL)
NEGATION = re.compile(r"\b(?:no|without|avoid|do not use|don't use)\s+([^.!?;\n]{1,240})", re.IGNORECASE)
RULES = {
    "function calls": r"(?:built[- ]?in |function |method )?calls?",
    "imports": r"imports?(?: statements?)?",
    "Boolean operators": r"(?:Boolean|logical) operators?",
    "comprehensions": r"(?:(?:list|dict|set) )?comprehensions?",
}
EXCLUDED = {
    "function calls": (ast.Call,),
    "imports": (ast.Import, ast.ImportFrom),
    "Boolean operators": (ast.BoolOp, ast.Not),
    "comprehensions": (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp),
}
NO_REBIND = re.compile(
    r"\b(?:do not|don't|never)\s+reassign\s+`?([a-zA-Z_]\w*)`?",
    re.IGNORECASE,
)
STATEMENT_SUBSET = re.compile(
    r"\buse\s+(only\s+)?assignments,\s*for,\s*comparisons\s+and\s+if(\s+only)?(?=[.!?;]|$)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Restrictions:
    banned: tuple[str, ...] = ()
    protected: tuple[str, ...] = ()
    expression: bool = False
    statement_subset: bool = False

    def guidance(self):
        lines = ["Return exactly one fenced Python block. Put the requested source in the final answer."]
        if "function calls" in self.banned:
            lines.append(
                "Use direct iteration over inputs, local accumulator variables, indexing or slicing "
                "where useful. The solution should contain zero calls, including builtins and methods."
            )
        if "imports" in self.banned:
            lines.append("Use Python syntax and the existing inputs without loading modules.")
        if "Boolean operators" in self.banned:
            lines.append("Use separate or nested if statements instead of combining tests with and/or/not.")
        if "comprehensions" in self.banned:
            lines.append("Use ordinary statements instead of comprehensions or generator expressions.")
        if self.protected:
            lines.append(f"Keep these existing bindings intact: {', '.join(self.protected)}.")
        if self.expression:
            lines.append("Leave the result as the final expression.")
        if self.statement_subset:
            lines.append(
                "Before the final expression, use only assignments, for loops and if statements. "
                "Use a local flag and nested if statements to skip work inside the loop. "
                "Do not use break, continue, while, return, definitions or standalone expressions."
            )
        lines.append("Check the source itself against the restrictions before you finish.")
        return "\n".join(lines)


def request_constraints(question):
    # Ignore fenced examples. Only the user's prose can declare restrictions.
    prose = []
    fenced = False
    for line in question.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced:
            prose.append(line)
    text = "\n".join(prose)
    if not re.search(r"\bpython\b", text, re.IGNORECASE):
        return None
    negated = NEGATION.findall(text)
    items = [
        item.strip().lower().removeprefix("no ").removeprefix("any ")
        for phrase in negated
        for item in re.split(r",|\b(?:and|or|nor)\b", phrase)
    ]
    banned = tuple(
        name for name, pattern in RULES.items()
        if any(re.fullmatch(pattern, item, re.IGNORECASE) for item in items)
    )
    protected = NO_REBIND.findall(text)
    for phrase in negated:
        protected.extend(re.findall(r"\breassignment\s+of\s+`?([a-zA-Z_]\w*)`?", phrase, re.IGNORECASE))
    protected = tuple(dict.fromkeys(protected))[:8]
    subset = STATEMENT_SUBSET.search(text)
    statement_subset = bool(subset and any(subset.groups()))
    if not (banned or protected or statement_subset):
        return None
    expression = bool(re.search(r"\b(?:final|last) expression\b", text, re.IGNORECASE))
    return Restrictions(banned, protected, expression, statement_subset)


def violations(answer, restrictions):
    if len(answer) > 6200:
        return ("one bounded Python block",)
    block = FENCE.fullmatch(answer)
    if not block:
        return ("one fenced Python block",)
    try:
        tree = ast.parse(block[1])
        # Compile only to check syntax and statement placement. No code is run.
        compile(tree, "<local Python draft>", "exec")
    except (SyntaxError, ValueError, RecursionError):
        return ("valid Python syntax",)
    nodes = list(ast.walk(tree))
    if len(nodes) > 500 or not tree.body:
        return ("one bounded Python block",)
    issues = [
        f"forbidden {name}" for name in restrictions.banned
        if any(isinstance(node, EXCLUDED[name]) for node in nodes)
    ]
    if restrictions.protected and any(
        isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del))
        and node.id in restrictions.protected for node in nodes
    ):
        issues.append("changes to protected input bindings")
    if restrictions.expression and not isinstance(tree.body[-1], ast.Expr):
        issues.append("missing final expression")
    if restrictions.statement_subset:
        allowed = (ast.Assign, ast.AugAssign, ast.For, ast.If)
        final = tree.body[-1]
        outside = {
            type(node).__name__ for node in nodes
            if isinstance(node, ast.stmt) and not isinstance(node, allowed)
            and not (node is final and isinstance(node, ast.Expr))
        }
        if outside:
            issues.append("statements outside the requested subset: " + ", ".join(sorted(outside)[:4]))
    return tuple(issues)
