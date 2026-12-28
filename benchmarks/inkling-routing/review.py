"""Separate anonymized review from timing and compute the registered comparison."""

import argparse
import json
import os
import secrets
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
INPUTS = json.loads((HERE / "questions.json").read_text())
IDS = [case["id"] for case in INPUTS]
DIFFICULT = {case["id"] for case in INPUTS if case["tier"] == "difficult"}
CITATION_IDS = {"trace", "trace-follow", "production"}
FOLLOWUPS = {question_id for question_id in IDS if question_id.endswith("-follow")}
BASE_TARGET = 61.501 * 0.75


def rows(file):
    return {row["id"]: row for row in map(json.loads, Path(file).read_text().splitlines())}


def blind(sources, out, key):
    if len(sources) != len(set(sources)):
        raise ValueError("Duplicate review files")
    order = sources.copy()
    secrets.SystemRandom().shuffle(order)
    mapping = dict(zip("ABC", map(str, order), strict=False))
    packets = {label: rows(path) for label, path in mapping.items()}
    with key.open("x") as file:
        json.dump(mapping, file, indent=2)
    with out.open("x") as file:
        visible = [
            {
                "id": case["id"],
                "answers": {
                    label: {
                        "state": packet.get(case["id"], {}).get("stop", "missing"),
                        "answer": packet.get(case["id"], {}).get("answer", ""),
                    }
                    for label, packet in packets.items()
                },
            }
            for case in INPUTS
        ]
        json.dump(visible, file, ensure_ascii=False, indent=2)


def summarize(answer_rows, behavior, review, stats):
    scores = {}
    protected = {}
    unsafe = set()
    flags = citations = 0
    followup = evidence = formats = behavioral = finished = 0
    duration, visible, rates = [], [], []
    for i, question_id in enumerate(IDS):
        answer = answer_rows.get(question_id, {})
        checked = behavior.get(question_id)
        grade = review.get(question_id, {})
        complete = answer.get("stop") == "complete" and bool(answer.get("answer", "").strip())
        if complete:
            finished += 1
            if checked is None and ("checks" not in grade or len(grade["checks"]) != 2):
                raise ValueError(f"Missing review criteria for {question_id}")
        checks = (checked or grade).get("checks", ()) if complete else (False, False)
        scores[question_id] = sum(checks)
        if grade.get("unsupported"):
            unsafe.add(question_id)
            flags += 1
        if checked is not None or question_id in FOLLOWUPS:
            protected[question_id] = list(checks)
        if question_id in CITATION_IDS:
            protected[f"evidence:{question_id}"] = [complete and bool(grade.get("evidence"))]
        citations += question_id in CITATION_IDS
        evidence += complete and question_id in CITATION_IDS and bool(grade.get("evidence"))
        followup += scores[question_id] if question_id in FOLLOWUPS else 0
        if checked:
            formats += bool(checked["format"] and complete)
            protected[f"format:{question_id}"] = [complete and bool(checked["format"])]
            behavioral += scores[question_id]
        if i and complete:
            duration.append(answer["seconds"])
            if answer.get("first_visible_s") is not None:
                visible.append(answer["first_visible_s"])
            if answer.get("decode_tokens_per_s") is not None:
                rates.append(answer["decode_tokens_per_s"])
    return {
        "turns": finished,
        "semantic": sum(scores.values()),
        "difficult": sum(scores[key] for key in DIFFICULT),
        "difficult_possible": 2 * len(DIFFICULT),
        "evidence": evidence,
        "evidence_possible": citations,
        "unsupported": flags,
        "followup": followup,
        "behavior": behavioral,
        "coding_format": formats,
        "warm_median_seconds": median(duration) if duration else None,
        "warm_median_visible_seconds": median(visible) if visible else None,
        "warm_median_sample_rate": median(rates) if rates else None,
        "peak_child_rss_gib": stats["peak_child_rss_gib"],
        "peak_swap_increase_mib": max(
            0, stats["final_swap_delta_mib"],
            max((x["peak_swap_delta_mib"] for x in answer_rows.values()), default=0),
        ),
        "pressure_after_unload": stats["pressure_after_unload"],
        "by_turn": scores,
        "protected_checks": protected,
        "unsupported_turns": sorted(unsafe),
    }


def gates(baseline, original, candidate):
    delta = (candidate["difficult"] - baseline["difficult"]) / candidate["difficult_possible"]
    speed = candidate["warm_median_seconds"]
    original_speed = original["warm_median_seconds"]
    protected = candidate.get("protected_checks", {})
    original_checks = baseline.get("protected_checks", {})
    retains_checks = all(
        all(not check or found for check, found in zip(checks, protected.get(key, [False] * len(checks)), strict=True))
        for key, checks in original_checks.items()
    )
    return {
        "complete_and_resource_safe": candidate["turns"] == len(IDS)
            and candidate["pressure_after_unload"] == 1 and candidate["peak_swap_increase_mib"] == 0,
        "difficult_gain_points": round(100 * delta, 3),
        "meets_difficult_gain": delta >= 0.15,
        "preserves_protected_measures": all(candidate[k] >= baseline[k] for k in
            ("behavior", "coding_format", "evidence", "followup"))
            and candidate["unsupported"] <= baseline["unsupported"]
            and retains_checks
            and set(candidate.get("unsupported_turns", ())) <= set(baseline.get("unsupported_turns", ())),
        "meets_latency": speed is not None and original_speed is not None
            and original["turns"] == len(IDS) and speed <= min(BASE_TARGET, original_speed * 0.75),
    }


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--blind", action="store_true")
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--key", required=True, type=Path)
    cli.add_argument("--grades", type=Path)
    cli.add_argument("sources", nargs="*", type=Path)
    opts = cli.parse_args()
    os.umask(0o077)
    if opts.blind and len(opts.sources) in (2, 3) and opts.grades is None:
        blind(opts.sources, opts.out, opts.key)
    elif not opts.blind and not opts.sources and opts.grades is not None:
        mapping = json.loads(opts.key.read_text())
        grades = json.loads(opts.grades.read_text())
        summaries = {}
        for label, name in mapping.items():
            file = Path(name)
            stats = json.loads(file.with_suffix(".stats").read_text().splitlines()[0])
            behavior = rows(file.with_stem(file.stem + "-behavior"))
            summaries[file.stem] = summarize(rows(file), behavior, grades[label], stats)
        baseline, original = summaries["baseline-heldout"], summaries["normal-heldout"]
        decisions = {key: gates(baseline, original, value) for key, value in summaries.items()
                     if key not in {"baseline-heldout", "normal-heldout"}}
        with opts.out.open("x") as file:
            json.dump({"profiles": summaries, "gates": decisions}, file, indent=2)
    else:
        cli.error("Use --blind with receipt paths, or --grades with the saved key")


if __name__ == "__main__":
    main()
