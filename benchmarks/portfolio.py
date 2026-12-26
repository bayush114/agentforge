"""Offline portfolio evaluation. Run against a selected AgentForge checkout."""

import argparse
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path
from time import monotonic
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.resolve()))
from tasks import check, exercise

PINS = {
    "job-compass": "4e7809a96bca72b06a5279660584b90f5c64a4c6",
    "next-set": "36a1ea2bcfd50c7a53d8183f30dbac4b14c137f1",
}
JC = "backend/main.py backend/feeds.py backend/database.py backend/radar.py backend/radar_worker.py"
NS = "lib/model.ts lib/local.ts lib/sync-client.ts lib/sync-server.ts app/api/sync/route.ts app/tracker.tsx drizzle/0000_chilly_tag.sql"
# Rubrics are never sent to the model. Evidence requires a path and a relevant line.
QUESTIONS = {
    "J1": (
        "explain",
        "When importing Lever postings, what are the page size, pagination cap and exact stop condition? What happens at the cap?",
        "100 per page, short page stops, 50 full pages raise",
        {"backend/feeds.py": [(12, 13), (55, 76)]},
    ),
    "J2": (
        "ask",
        "Debug a duplicate feed import. Why did last_seen_at advance while my edited job payload and version survived? Identify the write guard.",
        "conflict does nothing, only null or older last_seen_at is updated",
        {"backend/main.py": [(153, 163)]},
    ),
    "J3": (
        "review",
        "Review the working change to update. Give a concrete two-editor race, its consequence and a precise fix.",
        "lost update after both prechecks, restore version predicate on write",
        {"backend/main.py": [(244, 260)]},
    ),
    "J4": (
        "plan",
        "Design a fourth job board adapter. Where should normalization live and how should the existing ingestion transaction handle a malformed downstream page?",
        "postings/listing, failed run with rollback or no partial jobs",
        {"backend/feeds.py": [(16, 20), (40, 104)], "backend/main.py": [(280, 326)]},
    ),
    "N1": (
        "explain",
        "Which migration indexes support retry-safe inserts and ordered per-account pulls? Give both index names and column orders.",
        "entries_user_record(user_id,record_id), entries_user_sequence(user_id,sequence)",
        {"drizzle/0000_chilly_tag.sql": [(10, 11)]},
    ),
    "N2": (
        "ask",
        "Debug stale sync status. How does the tracker schedule periodic sync and avoid overlapping calls if another trigger arrives? Give the exact interval.",
        "30000 ms timer, syncing.current with retry.current and loop",
        {"app/tracker.tsx": [(233, 259), (262, 277)]},
    ),
    "N3": (
        "review",
        "Review the changed acknowledgement logic. Give an example of two sent IDs and an invalid server reply that now passes validation. Propose a fix.",
        "equal length wrong or duplicate ID passes, verify all sent IDs",
        {"lib/sync-client.ts": [(57, 67)]},
    ),
    "N4": (
        "plan",
        "Plan safe retry after a lost upload acknowledgement. Explain exactly which DB operation prevents duplication and which client action removes pending IDs. Include a regression test.",
        "composite conflict ignore, acknowledge after validated ack, retry check",
        {"lib/sync-server.ts": [(36, 55)], "lib/sync-client.ts": [(56, 68)]},
    ),
}
MUTATIONS = {
    "J3": (
        "backend/main.py",
        "Job.id == id, Job.version == data.version",
        "Job.id == id",
    ),
    "N3": (
        "lib/sync-client.ts",
        "ack.length !== records.length ||\n      !records.every((r) => ack.includes(r.id))",
        "ack.length !== records.length",
    ),
}


def load_sources(parent, project):
    from agentforge.workspace import PRIVATE, git

    files = {}
    for name in (JC if project == "job-compass" else NS).split():
        code = git(
            parent / project, "cat-file", "blob", PINS[project] + ":" + name
        ).decode()
        if name == "backend/main.py":
            # Omit deployment/auth setup and routes unrelated to the tasks. Preserve line numbers.
            code = "".join(
                line
                if (80 <= i <= 165 or 209 <= i <= 325) and not PRIVATE.search(line)
                else "\n"
                for i, line in enumerate(code.splitlines(True), 1)
            )
        if name == "backend/radar.py":
            code = "".join(code.splitlines(True)[:126])
        if PRIVATE.search(code):
            raise ValueError("Review fixture before use: " + name)
        files[name] = code
    return files


def install(root, files):
    from agentforge.examples import initialize

    for name in files:
        (root / name).parent.mkdir(exist_ok=True, parents=True)
    initialize(root, files)


class Probe:
    def __init__(self, coder, revision):
        self.coder = coder
        self.revision = revision
        self.calls = 0
        self.response = ""

    def generate(self, request, instruction):
        self.calls += 1
        self.response = self.coder.generate(request, instruction)
        return self.response

    def __call__(self, request):
        self.calls += 1
        return self.coder(request)


def evaluate(case, source, coder, revision):
    import mlx.core as mx

    from agentforge import session

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        if case in QUESTIONS:
            mode, question, _, _ = QUESTIONS[case]
            install(root, source)
            if case in MUTATIONS:
                name, old, new = MUTATIONS[case]
                if source[name].count(old) != 1:
                    raise ValueError("Review mutation no longer applies")
                (root / name).write_text(source[name].replace(old, new))
        else:
            question, files, hidden = exercise(case, source)
            install(root, files)
        mx.clear_cache()
        mx.reset_peak_memory()
        model = Probe(coder, revision)
        start = monotonic()
        out = io.StringIO()
        status = "answer"
        try:
            with contextlib.redirect_stdout(out):
                if case in QUESTIONS:
                    session.answer(root, mode, question, model)
                else:
                    with patch.object(session, "approve", return_value=True):
                        status = session.repair(root, question, model)
        except (ValueError, RuntimeError, OSError) as exc:
            status = "blocked: " + str(exc)[:150]
        elapsed = monotonic() - start
        result = {
            "id": case,
            "seconds": round(elapsed, 2),
            "peak_gib": round(mx.get_peak_memory() / 2**30, 2),
            "calls": model.calls,
            "retries": max(0, model.calls - 1),
            "status": status,
        }
        if case in QUESTIONS:
            result["answer"] = model.response
        else:
            result["checks"] = check(root, case, files, hidden, status)
        return result


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--agent", type=Path, required=True)
    cli.add_argument("--projects", type=Path, required=True)
    cli.add_argument("--model", default="9b")
    cli.add_argument(
        "--cases",
        nargs="+",
        choices=[*QUESTIONS, "J5", "J6", "N5", "N6"],
        default=[*QUESTIONS, "J5", "J6", "N5", "N6"],
    )
    args = cli.parse_args()
    sys.path.insert(0, str(args.agent.resolve()))
    from agentforge.model import MODELS, LocalCoder

    start = monotonic()
    coder = LocalCoder(args.model)
    print(
        json.dumps(
            {"model": args.model, "load_seconds": round(monotonic() - start, 2)}
        ),
        flush=True,
    )
    for key in args.cases:
        source = load_sources(
            args.projects, "job-compass" if key.startswith("J") else "next-set"
        )
        print(
            json.dumps(evaluate(key, source, coder, MODELS[args.model][1])), flush=True
        )


if __name__ == "__main__":
    main()
