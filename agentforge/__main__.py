import argparse
from pathlib import Path

from .demo import demo
from .engine import execute
from .model import DEFAULT, MODELS, weights
from .session import MODES, Backend, answer, chat, repair, rollback


def main():
    cli = argparse.ArgumentParser(
        prog="forge", description="Local engineering assistant"
    )
    sub = cli.add_subparsers(dest="command", required=True)
    for name in ["download", "demo", "chat", "run", "undo", *MODES]:
        cmd = sub.add_parser(name)
        if name != "undo":
            cmd.add_argument("--model", choices=MODELS, default=DEFAULT)
        if name not in ("download", "demo"):
            cmd.add_argument("repo", type=Path, nargs="?", default=Path.cwd())
        if name == "undo":
            cmd.add_argument("--run", required=True)
        if name in MODES:
            cmd.add_argument("--task", default="Explain the main project components")
        if name == "run":
            cmd.add_argument("--task", required=True)
            cmd.add_argument("--edit", action="append")
            cmd.add_argument("--test", action="append")
            cmd.add_argument(
                "--regression",
                action="append",
                help="extra test file checked after the primary suite",
            )
            cmd.add_argument("--context", action="append")
            cmd.add_argument("--suite", choices=["unittest", "pytest", "node"])
            cmd.add_argument("--attempts", type=int, choices=[1, 2, 3], default=2)
    args = cli.parse_args()
    if args.command == "undo":
        return rollback(args.repo, args.run)
    backend = Backend(args.model)
    if args.command == "chat":
        return chat(args.repo, backend)
    if args.command == "download":
        weights(download=True, key=args.model)
        print("Model cached")
        return 0
    if args.command in MODES:
        return answer(args.repo, args.command, args.task, backend)
    if args.command == "demo":
        from functools import partial

        status = demo(partial(execute, revision=backend.revision), backend)
    else:
        status = repair(
            args.repo,
            args.task,
            backend,
            args.edit,
            args.test,
            args.context,
            args.suite,
            args.attempts,
            args.regression,
        )
    return 0 if status in {"applied", "review"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
