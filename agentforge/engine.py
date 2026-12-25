"""The model proposes text. Only the host owns files, tests and approvals."""

import json
import os
import tempfile
import time
from pathlib import Path

from . import workspace
from .model import REVISION
from .runner import run_tests


class Journal:
    def __init__(self, base=None):
        base = base or Path.home() / ".agentforge" / "runs"
        base.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = Path(tempfile.mkdtemp(prefix="run-", dir=base))
        print("Run directory:", self.path)

    def event(self, event, **fields):
        with (self.path / "events.jsonl").open("a") as out:
            print(json.dumps(dict(time=time.time(), event=event, **fields)), file=out)
            out.flush()
            os.fsync(out.fileno())


def proposal(raw, source):
    if len(raw) > 12000:
        raise ValueError("Response too long")
    message = raw.strip()
    if message.startswith("```json\n") and message.endswith("```"):
        message = message[8:-3]
    obj = json.loads(message)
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
    compile(result, "<proposal>", "exec", dont_inherit=True)
    return obj["plan"], result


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
    runner=run_tests,
    logs=None,
):
    journal = Journal(logs)
    log = journal.event

    def allowed(action):
        accepted = approve(action)
        log("approval", action=action, accepted=accepted)
        return accepted

    def check(files, attempt):
        result = runner(files, tests)
        log("tests", attempt=attempt, status=result.status)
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
        head, files = before = workspace.snapshot(root, target, tests, context)
        log(
            "inspected",
            head=head,
            target=target,
            inputs=list(files),
            revision=REVISION,
            limit=attempts,
        )
        print("HEAD", head, "Editable:", target, "Read-only:", *tests, *context)
        if not allowed("Run selected baseline tests in the macOS sandbox"):
            return finish("declined")
        baseline = check(files, 0)
        request = {
            "task": task,
            "editable": {target: files[target]},
            "read_only": {n: files[n] for n in tests + context},
            "baseline": baseline.detail or baseline.status,
        }
        for attempt in range(1, attempts + 1):
            log("generation", attempt=attempt)
            raw = model(request)
            try:
                plan, result = proposal(raw, files[target])
            except (ValueError, SyntaxError, RecursionError) as exc:
                log("rejected", attempt=attempt, reason=type(exc).__name__)
                request["feedback"] = (
                    f"Invalid response: {str(exc)[:180]}. Try a smaller exact edit."
                )
                continue
            patch = workspace.diff(target, files[target], result)
            name = f"attempt-{attempt}.diff"
            (journal.path / name).write_text(patch)
            log("proposed", attempt=attempt, diff=name, plan=plan[:500])
            print("Plan:", ascii(plan))
            display(patch)
            if not allowed("Test this exact edit in a disposable copy"):
                return finish("declined")
            checked = check({**files, target: result}, attempt)
            if checked.status != "passed":
                request["feedback"] = {
                    "failed_patch": patch,
                    "status": checked.status,
                    "diagnostic": checked.detail,
                }
                continue
            (journal.path / "verified.diff").write_text(patch)
            if not allowed("Apply the tested diff to the working tree without staging"):
                return finish("review")
            workspace.apply(root, before, target, tests, context, patch)
            return finish("applied")
        return finish("exhausted")
    except BaseException as exc:
        log("error", kind=type(exc).__name__)
        raise
