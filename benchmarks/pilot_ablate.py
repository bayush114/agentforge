"""Follow-up diagnostics only, using previously seen cases. No answer keys."""

import json
import sys
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop_probe import host
from pilot_tasks import CASES

from pilot import worker


def guard():
    if host()["pressure"] != 1:
        raise SystemExit("Pressure guard")


def main():
    guard()
    provider = worker.MLXProvider("9b")
    original = worker.ROLES.copy()
    for variant in ["no-role-tip", "check-example"]:
        worker.ROLES = {
            k: (
                pattern,
                ""
                if variant == "no-role-tip"
                else hint
                + " Before concluding, show the decisive example with exact values. Check your proposed solution against it, and correct any contradictions.",
            )
            for k, (pattern, hint) in original.items()
        }
        for case, question, doc in CASES:
            guard()
            start = monotonic()
            req = {"question": question, "document": doc}
            role, _ = worker.route(req, ["9b"])
            tokens, _ = worker.prepare(req, role, provider.encode)
            text = []
            for piece, finish, count in provider.stream(tokens):
                if count % 32 == 0:
                    guard()
                if monotonic() - start > 120:
                    raise TimeoutError(case)
                text.append(piece)
            print(
                json.dumps(
                    {
                        "variant": variant,
                        "case": case,
                        "answer": "".join(text),
                        "tokens": count,
                        "wall": round(monotonic() - start, 3),
                        "limited": finish == "length",
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
