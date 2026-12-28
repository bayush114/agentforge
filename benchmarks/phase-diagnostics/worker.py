"""Model-count diagnostics for one disposable pinned GGUF worker."""

import ctypes
import json
import sys
from pathlib import Path

if __name__ == "__main__":
    print(json.dumps({"phase": "python_ready"}), flush=True)

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
from pilot import base_worker, native
from pilot.diagnostic_trial_base import GgufTrial, PROFILES, TextChannel

CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_char_p)
MARKERS = {
    "qwen38": ("<think>", "</think>", "<|im_end|>", "<|endoftext|>"),
    "inkling": (
        "<|message_model|>", "<|content_text|>", "<|content_thinking|>",
        "<|end_message|>", "<|content_model_end_sampling|>",
    ),
}


class ObservedChannel(TextChannel):
    def accept(self, token):
        previous = self.visible
        text = super().accept(token)
        if self.visible != previous:
            base_worker.emit(phase="final_channel_open" if self.visible else "final_channel_closed")
        return text


class ObservedTrial(GgufTrial):
    def __init__(self, profile, brief):
        base_worker.emit(phase="bridge_open_start")
        library = ctypes.CDLL(str(CODE / "trial-engine/inference.dylib"))
        self.callback = CALLBACK(lambda name: base_worker.emit(phase=name.decode("ascii")))
        library.forge_phase_hook.argtypes = [CALLBACK]
        library.forge_phase_hook.restype = None
        library.forge_phase_hook(self.callback)
        base_worker.emit(phase="bridge_ready")
        super().__init__(profile)
        library.forge_marker.argtypes = [ctypes.c_char_p, ctypes.c_int]
        library.forge_marker.restype = ctypes.c_int
        self.brief = brief
        if brief and profile == "inkling":
            self.template = '{%- set reasoning_effort = "none" -%}' + self.template
        base_worker.emit(phase="vocab_ready")
        base_worker.emit(
            phase="markers",
            markers={name: library.forge_marker(name.encode(), len(name)) for name in MARKERS[profile]},
        )

    def encode(self, messages):
        original = native.render

        def render(source, rows, bos):
            prompt = original(source, rows, bos, thinking=self.profile == "qwen38" and not self.brief)

            def output_channel(_key):
                channel = ObservedChannel(self.profile, prompt)
                if self.brief and self.profile == "qwen38":
                    tail = prompt.rsplit("<|im_start|>assistant", 1)[-1]
                    channel.visible = tail.rstrip().endswith("</think>")
                return channel

            native.OutputChannel = output_channel
            return prompt

        native.render = render
        base_worker.emit(phase="template_start")
        try:
            result = native.Native.encode(self, messages)
        finally:
            native.render = original
        base_worker.emit(phase="template_done")
        return result

    def stream(self, tokens, **limits):
        last = 0
        for text, reason, count in super().stream(tokens, **limits):
            if count > last:
                base_worker.emit(token_progress=count)
                last = count
            yield text, reason, count


if __name__ == "__main__":
    profile = (CODE / "profile.txt").read_text().strip()
    mode = (CODE / "diagnostic-mode.txt").read_text().strip()
    if profile not in MARKERS or mode not in {"normal", "brief"}:
        raise SystemExit("Unsupported diagnostic profile")
    base_worker.PREFERRED = profile
    base_worker.ADMITTED = {profile: (PROFILES[profile], "benchmark-only")}
    base_worker.DIRECT = frozenset({profile})
    base_worker.installed = lambda: [profile]
    base_worker.main(lambda _key: ObservedTrial(profile, mode == "brief"))
