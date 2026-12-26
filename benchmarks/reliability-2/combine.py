"""Replay checked requests through the real pipe handler. Never load weights or score here."""

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from time import monotonic
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from pilot import worker
from pilot.checks import inspect_request


def check(req):
    start = monotonic()
    events = io.StringIO()
    with (
        patch.object(sys, "stdin", io.StringIO(json.dumps(req) + "\n")),
        redirect_stdout(events),
        patch.object(
            worker, "cached", side_effect=AssertionError("Unexpected inference")
        ),
    ):
        worker.main()
    seconds = monotonic() - start
    route, reply, done = map(json.loads, events.getvalue().splitlines())
    assert route["checked"] and done["done"] and done["count"] == 0
    return {
        "backend": "local",
        "mode": "checked",
        "role": route["model"],
        "answer": reply["delta"],
        "load_s": 0,
        "generated": 0,
        "first_s": seconds,
        "wall_s": seconds,
        "stop": "local",
    }


def combine(rows):
    questions = json.loads((HERE / "questions.json").read_text())
    if list(questions) != [r["case"] for r in rows]:
        raise ValueError("Incomplete or unordered run")
    for row in rows:
        key = row["case"]
        req = {"question": questions[key]}
        if inspect_request(req) is None:
            yield row
        else:
            yield {"case": key, **check(req)}


if __name__ == "__main__":
    rows = list(map(json.loads, Path(sys.argv[1]).read_text().splitlines()))
    for row in combine(rows):
        print(json.dumps(row))
