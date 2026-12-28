"""Measure template compilation separately, without loading any model tensors."""
import json
import statistics
import struct
import sys
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from jinja2.sandbox import ImmutableSandboxedEnvironment
from pilot import native

WIDTH = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}

def template(path):
    with path.open("rb") as handle:
        def read(code):
            return struct.unpack("<" + code, handle.read(struct.calcsize("<" + code)))
        def string():
            n, = read("Q")
            assert n <= 8 * 1024 * 1024
            return handle.read(n)
        def skip(kind):
            if kind == 8:
                string()
            elif kind == 9:
                subtype, count = read("IQ")
                assert count < 1_000_000
                if subtype == 8:
                    for _ in range(count):
                        string()
                else:
                    handle.seek(WIDTH[subtype] * count, 1)
            else:
                handle.seek(WIDTH[kind], 1)
        magic, version, _, count = read("4sIQQ")
        assert magic == b"GGUF" and version in (2, 3) and count < 40000
        for _ in range(count):
            key = string()
            kind, = read("I")
            if key == b"tokenizer.chat_template":
                assert kind == 8
                return string().decode("utf-8")
            skip(kind)
    raise ValueError("No template")

source = native.inkling_template(template(Path(sys.argv[1])))
rows = [
    [{"role":"user","content":f"Validate synthetic input {x}: epoch 120 + {x}"}]
    for x in range(24)
]
raw = ImmutableSandboxedEnvironment.from_string
compiled = None
def cached(env, text, *args, **kwargs):
    global compiled
    if compiled is None:
        compiled = raw(env, text, *args, **kwargs)
    assert text == source
    return compiled

def measure():
    times, answers = [], []
    for case in rows:
        start = perf_counter_ns()
        answers.append(native.render(source, case, ""))
        times.append((perf_counter_ns() - start) / 1e6)
    return times, answers

normal, normal_answers = measure()
with patch.object(ImmutableSandboxedEnvironment, "from_string", cached):
    reused, reused_answers = measure()
assert normal_answers == reused_answers
print(json.dumps({
    "renders": len(rows), "same_template_bytes": True,
    "median_compile_and_render_ms": round(statistics.median(normal),3),
    "median_reuse_and_render_ms": round(statistics.median(reused[1:]),3),
    "cold_cache_ms": round(reused[0],3),
}))
