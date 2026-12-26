"""Run one pinned model per process. Never accept external paths or instructions."""

import argparse
import json
import resource
import tempfile
import time
from pathlib import Path

from .engine import execute
from .examples import CASES, initialize
from .model import MODELS, LocalCoder


def measure(key, suite, seed=False):
    import mlx.core as mx

    task, files = CASES[suite]
    start = time.monotonic()
    coder = LocalCoder(key)
    loaded = time.monotonic()
    durations = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        initialize(root, files)
        sources = list(files)[:2]
        test = list(files)[2]

        def predict(request):
            if seed and "feedback" not in request:
                return json.dumps(
                    {
                        "plan": "Seed a type-correct logic failure",
                        "edits": [
                            {
                                "path": sources[0],
                                "old": "units // capacity"
                                if suite == "pytest"
                                else "tag.trim()",
                                "new": "0" if suite == "pytest" else '""',
                            }
                        ],
                    }
                )
            if seed and "failed_patch" not in request.get("feedback", {}):
                raise RuntimeError("Seed failed before reaching tests")
            t = time.monotonic()
            response = coder(request)
            durations.append(round(time.monotonic() - t, 2))
            return response

        status = execute(
            root,
            task,
            sources,
            [test],
            [],
            predict,
            lambda _: True,
            suite=suite,
            revision=MODELS[key][1],
        )
        changed = sum((root / n).read_text() != files[n] for n in sources)
        record = {
            "model": key,
            "suite": suite,
            "seed": seed,
            "status": status,
            "files_changed": changed,
            "load_s": round(loaded - start, 2),
            "generation_s": durations,
            "elapsed_s": round(time.monotonic() - start, 2),
            "peak_mlx_gib": round(mx.get_peak_memory() / 2**30, 2),
            "peak_rss_gib": round(
                resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**30, 2
            ),
        }
        print("METRICS", json.dumps(record))
        return status == "applied" and changed == 2


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("model", choices=MODELS)
    cli.add_argument("suite", choices=CASES)
    cli.add_argument("--seed", action="store_true")
    args = cli.parse_args()
    raise SystemExit(0 if measure(args.model, args.suite, args.seed) else 1)
