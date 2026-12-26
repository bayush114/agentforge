"""One paired run on frozen public source slices. Never load the scoring key here."""

import argparse
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from time import monotonic
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from portfolio import Probe, install, load_sources
from tasks import function

READ = {
    "F1": (
        "explain",
        "In the Ashby branch, which postings are skipped and which visibility values cause an error? How is source_id obtained from a URL with a query and a trailing slash?",
    ),
    "F2": (
        "debug",
        "Radar evidence for a current public post titled 'Hiring Senior Backend Engineer' with text 'NYC or remote' seems low. Compute its score and trace which location, technology and seniority adjustments apply.",
    ),
    "F3": (
        "review",
        "Review the changed retry logic in feeds.fetch. Trace repeated HTTP 503 responses, including attempts and sleeps. What changed for callers and how should it be fixed?",
    ),
    "S1": (
        "explain",
        "In addRecords, an empty guest cache receives two valid records with the same ID but different weights in one save. Which survives, what goes pending and what changes for a signed-in owner?",
    ),
    "S2": (
        "debug",
        "A pull returns an empty records array, cursor equal to the cached cursor and more=true. What happens before local persistence? Contrast the same reply with more=false and explain why.",
    ),
    "S3": (
        "review",
        "Review the working change to receive. Give a concrete out-of-order response example, its effect on future pulls and a minimal correction.",
    ),
}
MUTATE = {
    "F3": ("backend/feeds.py", "if attempt == 2:", "if attempt == 3:"),
    "S3": ("lib/local.ts", "Math.max(c.cursor, cursor)", "cursor"),
}
EDITS = ("F4", "F5", "S4", "S5")
CASES = (*READ, *EDITS)
NODE = 'import test from "node:test";\nimport assert from "node:assert/strict";\n'


def replace(code, old, new):
    if code.count(old) != 1:
        raise ValueError("Source drift")
    return code.replace(old, new)


def exercise(case, files):
    """Return prompt, files given to the agent and the isolated visible test path."""
    if case == "F4":
        source = "from urllib.parse import urlsplit\n\n" + function(
            files["backend/feeds.py"], "listing"
        )
        source = replace(
            source,
            "type(raw_id) not in (int, str)",
            "not isinstance(raw_id, (int, str))",
        )
        return (
            "Fix feed listing validation. Boolean IDs must never become posting identifiers. Preserve legitimate integer zero, strings and other validation.",
            {
                "feeds.py": source,
                "test_feeds.py": """import pytest
from feeds import listing

def test_invalid_flag():
    with pytest.raises(ValueError):
        listing(True,'Engineer','https://demo.invalid/jobs/2','','')
""",
            },
            "test_feeds.py",
        )
    if case == "F5":
        radar = files["backend/radar.py"]
        source = (
            "import re\nfrom urllib.parse import urlsplit, urlunsplit\n\n"
            + function(radar, "canonical_post")
        )
        source = replace(
            source, 'endswith(".linkedin.com")', 'endswith("linkedin.com")'
        )
        return (
            "Repair canonical_post domain matching in radar.py. Reject lookalike domains while retaining valid HTTPS posts on the apex and genuine subdomains. Preserve the canonical output.",
            {
                "radar.py": source,
                "test_radar.py": """import pytest
from radar import canonical_post

def test_lookalike():
    with pytest.raises(ValueError):
        canonical_post("https://notlinkedin.com/posts/activity-123456789123456789")
""",
            },
            "test_radar.py",
        )
    model = files["lib/model.ts"].splitlines(True)
    types = "".join(model[:3])
    if case == "S4":
        body = replace(model[13], ".filter(s=>s.done)", "")
        return (
            "Repair dailyVolume so unfinished sets do not contribute. Continue to aggregate completed session volume per day and ignore routine templates.",
            {
                "volume.ts": types + body,
                "volume.test.ts": NODE
                + """import {dailyVolume,type RecordEntry} from "./volume.ts";
const entry:RecordEntry={id:"x",kind:"session",date:"2025-06-01",exercises:[{id:"y",name:"A",target:5,increment:2,sets:[{weight:10,reps:5,done:false}]}]};
test("incomplete",()=>assert.equal(dailyVolume([entry])[0].value,0));
""",
            },
            "volume.test.ts",
        )
    if case != "S5":
        raise ValueError("Unknown case")
    header, tail = model[10].split(".sort(")
    sort = (
        "export function order(x:RecordEntry,y:RecordEntry){return "
        + tail.removesuffix(";}\n").removesuffix(")").split("=>")[1]
        + ";}\n"
    )
    sort = replace(sort, "x.id.localeCompare(y.id)", "y.id.localeCompare(x.id)")
    merge = (
        replace(header, "entries.set(r.id,r)", "entries.has(r.id)||entries.set(r.id,r)")
        + ".sort(order);}\n"
    )
    return (
        "Fix mergeRecords in merge.ts and order in order.ts. Incoming rows must replace cached rows by ID. Sort by ascending date then ascending ID without mutating inputs.",
        {
            "order.ts": types + sort,
            "merge.ts": 'import {order,type RecordEntry} from "./order.ts";\n' + merge,
            "merge.test.ts": NODE
            + """import {mergeRecords} from "./merge.ts";
const row={kind:"weight" as const,id:"z",date:"2025-06-01",weight:70};
test("replace",()=>assert.equal(mergeRecords([row],[{...row,weight:72}])[0].weight,72));
test("ties",()=>assert.equal(mergeRecords([row],[{...row,id:"a"}])[0].id,"a"));
""",
        },
        "merge.test.ts",
    )


def evaluate(case, source, coder, revision):
    import mlx.core as mx

    from agentforge import session

    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        if case in READ:
            mode, task = READ[case]
            install(root, source)
            if case in MUTATE:
                name, old, new = MUTATE[case]
                (root / name).write_text(replace(source[name], old, new))
        else:
            task, files, _ = exercise(case, source)
            install(root, files)
        probe = Probe(coder, revision)
        mx.clear_cache()
        mx.reset_peak_memory()
        start = monotonic()
        try:
            with redirect_stdout(io.StringIO()):
                if case in READ:
                    session.answer(root, mode, task, probe)
                    status = "answered"
                else:
                    with patch.object(session, "approve", return_value=True):
                        status = session.repair(root, task, probe, attempts=2)
        except (ValueError, RuntimeError, OSError) as exc:
            status = "blocked " + type(exc).__name__
        row = {
            "id": case,
            "seconds": round(monotonic() - start, 2),
            "peak_gib": round(mx.get_peak_memory() / 2**30, 2),
            "calls": probe.calls,
            "status": status,
        }
        if case in READ:
            row["answer"] = probe.response
        else:
            row["changes"] = {
                n: (root / n).read_text()
                for n in files
                if (root / n).read_text() != files[n]
            }
        return row


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--projects", type=Path, required=True)
    cli.add_argument("--agent", type=Path, required=True)
    args = cli.parse_args()
    sys.path.insert(0, str(args.agent.resolve()))
    from agentforge.model import REVISION, LocalCoder

    coder = LocalCoder("9b")
    for case in CASES:
        source = load_sources(
            args.projects, "job-compass" if case.startswith("F") else "next-set"
        )
        print(json.dumps(evaluate(case, source, coder, REVISION)), flush=True)


if __name__ == "__main__":
    main()
