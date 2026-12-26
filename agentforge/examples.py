"""Small cross-module regressions used only in temporary repositories."""

from .workspace import git

PY_TASK = (
    "Fix shipping quotes across packing.py and pricing.py. Round partially filled cartons "
    "up using integer math. Free shipping starts at the threshold inclusively. Otherwise "
    "charge 325 cents per carton. Keep the existing API."
)
PY = {
    "packing.py": """def cartons(units: int, capacity: int) -> int:
    if units < 0 or capacity <= 0:
        raise ValueError("invalid shipment")
    return units // capacity
""",
    "pricing.py": """from packing import cartons


def quote(units: int, subtotal: int, threshold: int = 5000) -> int:
    count = cartons(units, 6)
    if subtotal > threshold:
        return 0
    return count * 325
""",
    "test_shipping.py": """import pytest
from pricing import quote
from packing import cartons


@pytest.mark.parametrize("units,subtotal,cents", [
    (0, 10, 0), (1, 200, 325), (6, 4999, 325), (7, 4999, 650),
    (12, 5000, 0), (7, 5001, 0)
])
def test_shipping(units, subtotal, cents):
    assert quote(units, subtotal) == cents


def test_boundaries():
    assert quote(12, 200, 200) == 0
    assert cartons(10**20 + 1, 10) == 10**19 + 1
    with pytest.raises(ValueError):
        quote(-1, 300)
""",
}
TS_TASK = (
    "Fix the tag index in normalize.ts and index.ts. Trim and lowercase each tag, "
    "discard empty tags and deduplicate in first-seen order. Keep inputs unchanged."
)
TS = {
    "normalize.ts": """export function normalize(tag: string): string {
  return tag.trim();
}
""",
    "index.ts": """import { normalize } from "./normalize.ts";

export function tags(values: readonly string[]): string[] {
  const cleaned = values.map(normalize).filter(Boolean);
  return cleaned.sort();
}
""",
    "tags.test.ts": """import test from "node:test";
import assert from "node:assert/strict";
import { tags } from "./index.ts";
import { normalize } from "./normalize.ts";

test("normalize", () => assert.equal(normalize("  DevOps "), "devops"));
test("order and duplicates", () => {
  const raw = Object.freeze([" Zoo", "blue", "zoo", "", " BLUE ", "API"]);
  assert.deepEqual(tags(raw), ["zoo", "blue", "api"]);
});
test("empty", () => assert.deepEqual(tags(["", " "]), []));
test("distinct names", () => assert.deepEqual(tags(["z","a","z"]), ["z","a"]));
""",
}
CASES = {"pytest": (PY_TASK, PY), "node": (TS_TASK, TS)}


def initialize(root, files):
    git(root, "init", "-q", "--template=")
    for name, source in files.items():
        (root / name).write_text(source)
    git(root, "add", "--", *files)
    git(
        root,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-qm",
        "Reproduce cross-module regressions",
    )
