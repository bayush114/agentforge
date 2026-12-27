"""Calculate conservative local admission limits without opening network connections."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from packet import CASE_COUNT, FROZEN, MAX_INPUT_TOKENS, ORACLES, OUTPUT_TOKENS

PLAN_FILE = Path(__file__).with_name("trial.json")


def plan():
    return json.loads(PLAN_FILE.read_text())


def cost(model, input_tokens, output_tokens):
    return (
        Decimal(model["input_mtok"]) * input_tokens
        + Decimal(model["output_mtok"]) * output_tokens
    ) / 1_000_000


def budget(spec):
    rentals = {g["id"]: Decimal(g["max_hour"]) * g["minutes"] / 60 for g in spec["gpu"]}
    api = {
        m["id"]: cost(m, MAX_INPUT_TOKENS, OUTPUT_TOKENS) * CASE_COUNT
        for m in spec["claude"]
    }
    upper = (
        sum(rentals.values())
        + sum(api.values())
        + Decimal(spec["scoped_overhead_reserve_usd"])
        + Decimal(spec["contingency_usd"])
    )
    if (
        len(rentals) != 2
        or len(api) != 2
        or upper > Decimal(spec["approval_ceiling_usd"])
        or upper >= 10
    ):
        raise ValueError("Unapproved budget configuration")
    return {
        "compute_max_usd": {k: str(v) for k, v in rentals.items()},
        "claude_max_usd": {k: str(v) for k, v in api.items()},
        "planned_upper_usd": str(upper),
        "approval_ceiling_usd": spec["approval_ceiling_usd"],
    }


def intent(spec):
    data = {
        "plan": spec,
        "packet": FROZEN,
        "grading": ORACLES,
        "cases": CASE_COUNT,
        "max_input": MAX_INPUT_TOKENS,
        "max_output": OUTPUT_TOKENS,
    }
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
