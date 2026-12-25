import argparse
from pathlib import Path

from .demo import demo
from .engine import execute
from .model import LocalCoder, weights


def approve(action):
    return input(f"{action}? Type yes to continue: ").strip() == "yes"


def main():
    cli = argparse.ArgumentParser(description="AgentForge • local Python repairs")
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("download", help="cache the pinned public model")
    sub.add_parser("demo", help="run a fixed synthetic task in a disposable Git repo")
    run = sub.add_parser("run", help="review and test one Python edit")
    run.add_argument("repo", type=Path)
    run.add_argument("--task", required=True)
    run.add_argument("--edit", required=True)
    run.add_argument("--test", action="append", required=True)
    run.add_argument("--context", action="append", default=[])
    run.add_argument("--attempts", type=int, choices=[1, 2, 3], default=2)
    args = cli.parse_args()
    if args.command == "download":
        weights(download=True)
        print("Model cached")
        return 0
    coder = None

    def predict(request):
        nonlocal coder
        if coder is None:
            coder = LocalCoder()
        return coder(request)

    if args.command == "demo":
        status = demo(execute, predict)
    else:
        status = execute(
            args.repo,
            args.task,
            args.edit,
            args.test,
            args.context,
            predict,
            approve,
            attempts=args.attempts,
        )
    return 0 if status in {"applied", "review"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
