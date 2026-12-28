"""Benchmark-only adapter using the bundled template and existing restricted worker."""

import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
from pilot import native


class FinalChannel:
    """Only expose an explicit assistant-to-user message."""

    def __init__(self, prompt_suffix="assistant"):
        header, separator, _ = prompt_suffix.partition("<|message|>")
        self.header = header if not separator and len(header) <= 64 else None
        self.visible = bool(separator and header.strip() == "assistant to=user")

    def accept(self, piece):
        if piece == "<|start|>":
            self.header, self.visible = "", False
        elif piece in {"<|eot|>", "<|eom|>", "<|end_of_text|>"}:
            self.header, self.visible = None, False
        elif piece == "<|message|>":
            self.visible = (
                self.header is not None and self.header.strip() == "assistant to=user"
            )
            self.header = None
        elif self.header is not None:
            combined = self.header + piece
            self.header = combined if len(combined) <= 64 else None
        elif self.visible:
            return piece
        return ""


class Glimmer(native.Native):
    def __init__(self):
        # The isolated trial stages the pinned Glimmer file under the filename
        # used by the bridge's existing 6144-token Q8 cache profile.
        super().__init__("gem-compact", CODE / "trial-engine")
        self.bos = "<|begin_of_text|>"

    def encode(self, messages):
        rendered = native.render(self.template, messages, self.bos)
        suffix = rendered.rsplit("<|start|>", 1)[-1]
        native.OutputChannel = lambda _key: FinalChannel(suffix)
        return super().encode(messages)


if __name__ == "__main__":
    from pilot import base_worker

    model = "glimmer-study"
    base_worker.PREFERRED = model
    base_worker.ADMITTED = {model: ("Muse Glimmer 1.5 30B · INT4 Q4_K", "gem12.gguf")}
    base_worker.DIRECT = frozenset({model})
    base_worker.installed = lambda: [model]
    base_worker.main(lambda _key: Glimmer())
