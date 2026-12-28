"""Count only fixed control events on the pinned model. No generated analysis is recorded."""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pilot import native, base_worker

emit = base_worker.emit
start_stream = native.Native.stream
accept = native.OutputChannel.accept
render = native.render
counts = collections.Counter()

def instrumented_accept(self, piece):
    if self.harmony:
        if self.stage == 1 and piece in ("analysis", "commentary", "final"):
            counts["header_" + piece] += 1
        elif piece in ("<|channel|>", "<|message|>", "<|start|>", "<|end|>"):
            counts["known_marker"] += 1
    return accept(self, piece)

def instrumented_render(*args, **kwargs):
    result = render(*args, **kwargs)
    counts["template_low_effort"] = int("Reasoning: low" in result)
    return result

def instrumented_stream(self, tokens, **limits):
    for piece, reason, count in start_stream(self, tokens, **limits):
        if reason:
            emit(diagnostic=dict(counts), finish=reason, observed=count)
        if count % 16 == 1:
            emit(token_progress=count)
        yield piece, reason, count

def collect(**fields):
    if fields.get("done"):
        sys.stderr.write(json.dumps({"receipt": fields, "controls": dict(counts)}) + "\n")
        sys.stderr.flush()
        counts.clear()
    emit(**fields)

native.OutputChannel.accept = instrumented_accept
native.Native.stream = instrumented_stream
native.render = instrumented_render
base_worker.emit = collect
base_worker.main()
