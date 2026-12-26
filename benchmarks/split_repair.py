"""Unscored troubleshooting exercise. Two scoped requests, one proposal per request."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path[:0] = [
    str(Path(__file__).resolve().parent),
    str(Path(__file__).resolve().parents[1]),
]
from portfolio import install, load_sources
from tasks import check, exercise

from agentforge.engine import execute
from agentforge.model import LocalCoder
from agentforge.runner import run_tests


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--projects", type=Path, required=True)
    args = cli.parse_args()
    _, original, holdout = exercise("N6", load_sources(args.projects, "next-set"))
    coder = LocalCoder("9b")
    files = original.copy()
    test = "progress.test.ts"
    for module, task in [
        (
            "progress.ts",
            "Fix suggestion. An exercise can progress only if every set is completed at target and all weights are identical. Preserve the recommendation and public interface.",
        ),
        (
            "repeat.ts",
            "Fix nextExercises. Honor the caller's option and the recommendation returned by suggestion. Preserve each original weight for mixed sets. Reset completion.",
        ),
    ]:
        with TemporaryDirectory() as d:
            root = Path(d).resolve()
            view = files.copy()
            primary = test
            if module == "progress.ts":
                primary = "recommendation.test.ts"
                view[primary] = """import {suggestion} from "./progress.ts";
import test from "node:test";
import assert from "node:assert/strict";
const exercise={id:"a",name:"Row",target:6,increment:5,sets:[{done:true,weight:50,reps:6}]};
test("finished",()=>assert.equal(suggestion(exercise).increase,true));
test("partial",()=>assert.equal(suggestion({...exercise,sets:[...exercise.sets,{done:false,weight:50,reps:6}]}).increase,false));
"""
            install(root, view)
            # This fixed disposable example alone simulates approval.
            status = execute(
                root,
                task,
                [module],
                [primary],
                [n for n in view if n not in (module, primary)],
                coder,
                lambda _: True,
                suite="node",
                attempts=1,
            )
            if status != "applied":
                raise SystemExit(module + " stopped: " + status)
            files[module] = (root / module).read_text()
            if module == "repeat.ts" and (
                run_tests(files, [test], suite="node").status != "passed"
                or not check(root, "N6", original, holdout, status)
            ):
                raise RuntimeError("Combined result failed independent verification")
    print("Both scoped proposals passed the full original checks and holdout.")


if __name__ == "__main__":
    main()
