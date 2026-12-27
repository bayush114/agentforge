"""Offline anonymous review and sandboxed coding checks for the sealed trial."""

import argparse
import json
import math
import os
import random
import statistics
import sys
from decimal import Decimal
from pathlib import Path

SCALING = Path(__file__).resolve().parent
sys.path[:0] = [str(SCALING), str(SCALING.parents[1])]
from packet import ORACLES, digest, load

from agentforge.runner import run_tests
from pilot.structured import parse

STATES = {"complete", "length", "timeout", "pressure", "worker exit", "error"}


def prediction_rows(source, cases):
    if source.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Prediction file too large")
    rows = {}
    for raw in source.read_text().splitlines():
        row = json.loads(raw)
        case = row["id"]
        if case not in cases or case in rows or row["stop"] not in STATES:
            raise ValueError("Invalid case or duplicate result")
        if not isinstance(row["answer"], str) or len(row["answer"]) > 24000:
            raise ValueError("Invalid visible answer")
        seconds = row.get("seconds")
        if seconds is not None and (
            type(seconds) not in (int, float)
            or not math.isfinite(seconds)
            or seconds < 0
        ):
            raise ValueError("Invalid timing")
        rows[case] = row
    return rows


def private_oracles(path, cases):
    if digest(path) != ORACLES:
        raise ValueError("Grading material was not frozen for this packet")
    data = json.loads(path.read_text())
    if set(data) != set(cases):
        raise ValueError("Grading material does not match questions")
    return data


def decode_patch(answer, originals):
    answer = answer.strip()
    if answer.startswith("```json\n") and answer.endswith("\n```"):
        answer = answer[8:-4]
    data = parse(answer)
    if type(data) is not dict or set(data) != {"files", "answer"}:
        raise ValueError("Patch needs exactly files and answer")
    changed = data["files"]
    if (
        not isinstance(data["answer"], str)
        or type(changed) is not dict
        or not changed
        or not changed.keys() <= originals.keys()
    ):
        raise ValueError("Patch changes files outside its fixture")
    if any(
        type(content) is not str
        or not content.strip()
        or "\0" in content
        or len(content.encode()) > 12000
        for content in changed.values()
    ):
        raise ValueError("Invalid replacement file")
    if all(originals[name] == content for name, content in changed.items()):
        raise ValueError("No actual changes")
    return originals | {
        name: text if text.endswith("\n") else text + "\n"
        for name, text in changed.items()
    }


def grade_patch(answer, oracle):
    try:
        changed = decode_patch(answer, oracle["files"])
    except (ValueError, RecursionError):
        return "invalid patch"
    # The exact existing V1 sandbox applies. The model cannot choose test paths,
    # command, sandbox profile, resource limits, test source, or environment.
    test_name = "heldout_test.py"
    result = run_tests(changed | {test_name: oracle["tests"]}, [test_name], timeout=12)
    return result.status


def blind(packet, grading, runs, directory, verify):
    cases = {case["id"]: case for case in packet}
    outputs = []
    labels = set()
    for path in runs:
        name = path.stem
        if name in labels:
            raise ValueError("Duplicate run labels")
        labels.add(name)
        rows = prediction_rows(path, cases)
        for key, case in cases.items():
            row = rows.get(key, {"id": key, "stop": "missing", "answer": ""})
            outputs.append((name, case, row))
    random.SystemRandom().shuffle(outputs)
    audience = []
    key = {}
    for index, (name, case, row) in enumerate(outputs, 1):
        label = f"P{index:03d}"
        oracle = grading[case["id"]]
        coding = None
        if "files" in oracle:
            if not verify:
                coding = "not run"
            elif row["stop"] == "complete":
                coding = grade_patch(row["answer"], oracle)
            else:
                coding = row["stop"]
        audience.append(
            {
                "label": label,
                "case": case,
                "answer": row["answer"],
                "rubric": {
                    "semantic": oracle["semantic"],
                    "evidence": oracle["evidence"],
                },
            }
        )
        key[label] = {
            "run": name,
            "id": case["id"],
            "category": case["category"],
            "stop": row["stop"],
            "visible": bool(row["answer"].strip()),
            "coding": coding,
            "seconds": row.get("seconds"),
            "first_s": row.get("first_s"),
            "tokens": row.get("tokens"),
            "estimated_usd": row.get("estimated_usd"),
        }
    directory.mkdir(mode=0o700)
    for name, data in (
        ("review.json", audience),
        ("mapping.json", key),
        (
            "marks-template.json",
            {
                label: {
                    "semantic": [None, None],
                    "evidence": None,
                    "material_error": None,
                }
                for label in key
            },
        ),
    ):
        (directory / name).write_text(json.dumps(data, indent=2) + "\n")


def score(mapping, marks):
    if set(mapping) != set(marks):
        raise ValueError("Missing or extra blind labels")
    runs = {}
    for label, item in mapping.items():
        review = marks[label]
        flags = review["semantic"]
        if len(flags) != 2 or any(
            type(v) is not bool
            for v in [*flags, review["evidence"], review["material_error"]]
        ):
            raise ValueError("Incomplete review")
        done = item["stop"] == "complete" and item["visible"]
        runs.setdefault(item["run"], {})[item["id"]] = {
            **{k: v for k, v in item.items() if k not in {"id", "run"}},
            "semantic": sum(flags) if done else 0,
            "evidence": review["evidence"] and done,
            "material_error": review["material_error"] and done,
        }
    per_run = {}
    for name, rows in runs.items():
        all_rows = list(rows.values())
        coding = [r["coding"] for r in all_rows if r["coding"] is not None]
        open_cases = [r for r in all_rows if r["coding"] is None]
        durations = sorted(r["seconds"] for r in all_rows if r["seconds"] is not None)
        complete = [r for r in all_rows if r["stop"] == "complete" and r["visible"]]
        per_run[name] = {
            "n": len(rows),
            "visible_complete": len(complete),
            "semantic_items": sum(r["semantic"] for r in all_rows),
            "semantic_items_possible": 2 * len(rows),
            "open_complete_semantics": sum(r["semantic"] == 2 for r in open_cases),
            "evidence_cases": sum(r["evidence"] for r in all_rows),
            "material_errors": sum(r["material_error"] for r in all_rows),
            "coding_passed": None if "not run" in coding else coding.count("passed"),
            "coding_cases": len(coding),
            "median_s": statistics.median(durations) if durations else None,
            "p95_s": durations[math.ceil(0.95 * len(durations)) - 1]
            if durations
            else None,
            "detail": rows,
        }
    return per_run


def main():
    cli = argparse.ArgumentParser()
    sub = cli.add_subparsers(dest="command", required=True)
    mask = sub.add_parser("blind")
    mask.add_argument("packet", type=Path)
    mask.add_argument("grading", type=Path)
    mask.add_argument("out", type=Path)
    mask.add_argument("runs", nargs="+", type=Path)
    mask.add_argument("--verify-code", action="store_true")
    grade = sub.add_parser("score")
    grade.add_argument("mapping", type=Path)
    grade.add_argument("marks", type=Path)
    grade.add_argument("--journal", type=Path, action="append", default=[])
    args = cli.parse_args()
    os.umask(0o077)
    if args.command == "blind":
        packet = load(args.packet)
        grading = private_oracles(args.grading, {c["id"] for c in packet})
        blind(packet, grading, args.runs, args.out, args.verify_code)
    else:
        report = score(
            json.loads(args.mapping.read_text()), json.loads(args.marks.read_text())
        )
        for name, row in report.items():
            spend = [
                Decimal(case["estimated_usd"])
                for case in row["detail"].values()
                if case["estimated_usd"] is not None
            ]
            row["estimated_api_usd"] = str(sum(spend)) if spend else None
            row["estimated_compute_usd"] = "0" if name == "mac" else None
        for path in args.journal:
            label = path.name.removesuffix(".journal.json")
            journal = json.loads(path.read_text())
            if (
                not path.name.endswith(".journal.json")
                or journal["state"] != "terminated"
            ):
                raise ValueError(
                    "Only verified-terminated journals can contribute cost estimates"
                )
            report[label]["estimated_compute_usd"] = journal["estimated_compute_usd"]
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
