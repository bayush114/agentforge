"""The model proposes text. Only the host owns files, tests and approvals."""

import json
import os
import tempfile
import time
from pathlib import Path

from . import workspace
from .diagnostics import ensure_visible, expression_hints, focus
from .model import REVISION, PromptOverflow
from .runner import run_tests


class Journal:
    def __init__(self, base=None, resume=None):
        if resume:
            self.path = resume
            return
        base = base or Path.home() / ".agentforge" / "runs"
        base.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = Path(tempfile.mkdtemp(prefix="run-", dir=base))
        print("Run directory:", self.path)

    def event(self, event, **fields):
        with (self.path / "events.jsonl").open("a") as out:
            print(json.dumps(dict(time=time.time(), event=event, **fields)), file=out)
            out.flush()
            os.fsync(out.fileno())


def decode(raw):
    if len(raw) > 12000:
        raise ValueError("Response too long")
    message = raw.strip()
    if message.startswith("```json\n") and message.endswith("```"):
        message = message[8:-3]
    return json.loads(message)


def proposal(raw, source, python=True):
    obj = decode(raw)
    if not isinstance(obj, dict) or set(obj) != {"plan", "old", "new"}:
        raise ValueError("Return plan, old and new only")
    if not all(isinstance(v, str) for v in obj.values()) or not obj["plan"].strip():
        raise ValueError("Plan and edits must be strings with a nonempty plan")
    if not obj["old"] or source.count(obj["old"]) != 1:
        raise ValueError("old must match exactly once in original source")
    result = source.replace(obj["old"], obj["new"], 1)
    if (
        result == source
        or not result.endswith("\n")
        or "\r" in result
        or workspace.PRIVATE.search(result)
    ):
        raise ValueError("Invalid, sensitive or empty edit")
    if any(not c.isprintable() and c not in "\n\t" for c in result):
        raise ValueError("Unsupported control character")
    if python:
        compile(result, "<proposal>", "exec", dont_inherit=True)
    return obj["plan"], result


def edits(raw, editable):
    data = decode(raw)
    if len(editable) == 1 and isinstance(data, dict) and "edits" not in data:
        name = next(iter(editable))
        plan, code = proposal(raw, editable[name], name.endswith(".py"))
        return plan, {name: code}
    if (
        not isinstance(data, dict)
        or set(data) != {"plan", "edits"}
        or not isinstance(data["edits"], list)
        or not 1 <= len(data["edits"]) <= len(editable)
    ):
        raise ValueError("Return a plan and an edits array")
    changes = {}
    for edit in data["edits"]:
        if not isinstance(edit, dict) or set(edit) != {"path", "old", "new"}:
            raise ValueError("Use path, old and new for every edit")
        name = edit["path"]
        if not isinstance(name, str) or name not in editable or name in changes:
            raise ValueError("Edit each authorized source at most once")
        payload = json.dumps(
            {"plan": data["plan"], "old": edit["old"], "new": edit["new"]}
        )
        try:
            _, changes[name] = proposal(payload, editable[name], name.endswith(".py"))
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from exc
    return data["plan"], changes


def rejection_feedback(raw, visible, error):
    """Identify bad anchors without matching fuzzily or revealing omitted source."""
    reason = f"Invalid response: {str(error)[:180]}. Try a smaller exact edit."
    try:
        obj = decode(raw)
    except (ValueError, RecursionError):
        return reason
    if not isinstance(obj, dict) or not isinstance(obj.get("edits"), list):
        return reason
    hints = []
    for edit in obj["edits"][:5]:
        if not isinstance(edit, dict):
            continue
        name, old = edit.get("path"), edit.get("old")
        if (
            not isinstance(name, str)
            or name not in visible
            or not isinstance(old, str)
            or not old
        ):
            continue
        count = sum(chunk.count(old) for chunk in visible[name].split("…\n"))
        hints.append(f"{name}: {count} exact visible matches for {old[:100]!r}")
        if name.endswith(".ts") and count != 1:
            literals = expression_hints({name: visible[name]}).get(name, [])
            if literals:
                hints.append("Available exact fragments: " + json.dumps(literals[:3]))
    if not hints:
        return reason
    return (
        reason
        + " "
        + " | ".join(hints)
        + " No changes applied. Supply the complete corrected batch against the originals."
    )


def display(value):
    # Keep terminal controls and bidirectional overrides out of review prompts.
    print("".join(c if c.isprintable() or c == "\n" else ascii(c)[1:-1] for c in value))


def execute(
    root,
    task,
    target,
    tests,
    context,
    model,
    approve,
    *,
    attempts=2,
    runner=None,
    regressions=None,
    suite=None,
    revision=REVISION,
    logs=None,
):
    journal = Journal(logs)
    log = journal.event

    def allowed(action):
        accepted = approve(action)
        log("approval", action=action, accepted=accepted)
        return accepted

    def check(files, attempt, selected=None):
        selected = selected or tests
        result = (
            runner(files, selected)
            if runner
            else run_tests(files, selected, suite=suite)
        )
        log("tests", attempt=attempt, status=result.status, suite=suite, files=selected)
        print("Test status:", result.status)
        display(result.detail)
        return result

    def finish(status):
        log("finished", status=status)
        print("Outcome:", status)
        return status

    try:
        if (
            not 1 <= attempts <= 3
            or not task.strip()
            or len(task) > 1500
            or workspace.PRIVATE.search(task)
        ):
            raise ValueError("Choose 1–3 attempts and a short non-sensitive task")
        root = root.resolve()
        regressions = list(regressions or [])
        context = [*context, *regressions]
        head, files = before = workspace.snapshot(root, target, tests, context)
        names = workspace.targets(target)
        suite = suite or ("node" if names[0].endswith(".ts") else "unittest")
        if (suite == "node") != names[0].endswith(".ts"):
            raise ValueError("Wrong test runner for the selected language")
        log(
            "inspected",
            head=head,
            target=target,
            inputs=list(files),
            revision=revision,
            limit=attempts,
        )
        print(
            "HEAD",
            head,
            "Editable:",
            *names,
            "Tests:",
            suite,
            *tests,
            "Regression checks:",
            *regressions,
            "Context:",
            *context,
        )
        if not allowed("Run selected baseline tests in the macOS sandbox"):
            return finish("declined")
        baseline = check(files, 0)
        request = {
            "task": task,
            "editable": {},
            "read_only": {},
            "baseline": baseline.detail or baseline.status,
        }
        diagnostic = baseline.detail
        attempted = {}
        for attempt in range(1, attempts + 1):
            log("generation", attempt=attempt)
            for budget in (14500, 7200, 3600):
                snippets, definitions = focus(
                    files, names, [*tests, *regressions], task, diagnostic, budget
                )
                visible = {n: snippets[n] for n in names}
                request["editable"] = visible
                request["read_only"] = {
                    n: s for n, s in snippets.items() if n not in visible
                }
                request.pop("observed_symbols", None)
                if definitions:
                    # A complete, single-file fix already has its declaration in view.
                    if len(names) > 1 or snippets != files or attempt > 1:
                        request["observed_symbols"] = definitions
                    print("Failure references:", ", ".join(definitions))
                if snippets != files:
                    request["scope"] = (
                        "Partial excerpts. The ellipsis marks skipped lines. Edit only exact visible text."
                    )
                log(
                    "context",
                    attempt=attempt,
                    characters=sum(map(len, snippets.values())),
                    partial=snippets != files,
                    definitions=definitions,
                )
                try:
                    raw = model(request)
                    break
                except PromptOverflow:
                    if budget == 3600:
                        raise
                    print("Prompt too dense. Refocusing before generation.")
                    log("refocus", attempt=attempt, previous_budget=budget)
            try:
                plan, changes = edits(raw, {n: files[n] for n in names})
                ensure_visible(decode(raw), visible)
            except (ValueError, SyntaxError, RecursionError) as exc:
                log("rejected", attempt=attempt, reason=type(exc).__name__)
                print("Rejected:", type(exc).__name__)
                request["feedback"] = rejection_feedback(raw, visible, exc)
                continue
            patch = "".join(workspace.diff(n, files[n], s) for n, s in changes.items())
            identity = tuple(sorted(changes.items()))
            if identity in attempted:
                log("rejected", attempt=attempt, reason="duplicate")
                print("Repeated failed patch. Skipping execution.")
                request["feedback"] = {
                    "reason": "Repeated failed patch. Try a different implementation.",
                    "failed_patch": patch[:1600],
                    "diagnostic": attempted[identity],
                }
                continue
            name = f"attempt-{attempt}.diff"
            (journal.path / name).write_text(patch)
            log("proposed", attempt=attempt, diff=name, plan=plan[:500])
            print("Plan:", ascii(plan))
            display(patch)
            if not allowed("Test this exact edit in a disposable copy"):
                return finish("declined")
            checked = check({**files, **changes}, attempt)
            if checked.status == "passed" and regressions:
                print("Running additional regression checks in a fresh sandbox")
                checked = check({**files, **changes}, attempt, regressions)
            if checked.status != "passed":
                diagnostic = checked.detail
                attempted[identity] = checked.detail
                request["feedback"] = {
                    "failed_patch": patch[:2400],
                    "status": checked.status,
                    "diagnostic": checked.detail,
                }
                continue
            (journal.path / "verified.diff").write_text(patch)
            if not allowed("Apply the tested diff to the working tree without staging"):
                return finish("review")
            workspace.apply(
                root, before, target, tests, context, patch, changes, journal.path
            )
            return finish("applied")
        return finish("exhausted")
    except BaseException as exc:
        log("error", kind=type(exc).__name__)
        raise
