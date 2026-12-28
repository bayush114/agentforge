"""A disposable model adapter. The installed worker and its policy stay intact."""

import dataclasses
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
from pilot import native

PROFILES = {
    "qwen4": "Qwen4 35B A3B · LiteRT-LM Q3",
    "qwen38": "Qwen3.8 27B · UD-IQ4_XS",
    "inkling": "Inkling 2 Mini · mainline UD-IQ4_XS",
}


class TextChannel:
    def __init__(self, profile, prompt):
        self.profile = profile
        self.visible = False
        self.model_role = prompt.endswith("<|message_model|>")

    def accept(self, token):
        if self.profile == "qwen38":
            if token == "</think>":
                self.visible = True
                return ""
            if token in {"<think>", "<|im_end|>", "<|im_start|>"}:
                self.visible = False
                return ""
        else:
            if token == "<|message_model|>":
                self.model_role, self.visible = True, False
                return ""
            if token == "<|content_text|>":
                self.visible = self.model_role
                return ""
            if token == "<|end_message|>" or token.startswith("<|message_"):
                self.model_role, self.visible = False, False
                return ""
            if token.startswith("<|content_"):
                self.visible = False
                return ""
        return token if self.visible else ""


def inkling_template(source):
    # Transformers uses these tags to mark assistant spans for training masks.
    # Preserve rendered bytes and whitespace when Jinja renders text for inference.
    return source.replace("{%- generation -%}", "{%- if true -%}").replace(
        "{%- endgeneration -%}", "{%- endif -%}"
    )


class GgufTrial(native.Native):
    def __init__(self, profile):
        if profile == "inkling":
            # Keep the looped model's sparse expert tensors CPU-mapped.
            native.MODELS["gem12"] = (PROFILES[profile], "", True)
        super().__init__("gem-compact", CODE / "trial-engine")
        self.profile = profile
        self.bos = ""
        if profile == "inkling":
            self.template = inkling_template(self.template)

    def encode(self, messages):
        # Only the disposable worker changes the template thinking option.
        original = native.render

        def render(source, rows, bos):
            prompt = original(source, rows, bos, thinking=self.profile == "qwen38")
            native.OutputChannel = lambda _key: TextChannel(self.profile, prompt)
            return prompt

        native.render = render
        try:
            return super().encode(messages)
        finally:
            native.render = original


@dataclasses.dataclass(frozen=True)
class Rendered:
    rows: list
    estimate: int

    def __len__(self):
        return self.estimate


def lite_visible(chunk):
    if chunk.get("role") != "assistant":
        return ""
    content = chunk.get("content") or []
    if isinstance(content, str):
        return content
    return "".join(
        part.get("text", "")
        for part in content
        if isinstance(part, dict)
        and part.get("type") == "text"
        and isinstance(part.get("text"), str)
    )


class LiteTrial:
    max_input = 4400

    def __init__(self):
        sys.path.insert(0, str(CODE / "lite-vendor"))
        import litert_lm as lite

        self.lite = lite
        self.engine = lite.Engine(
            str(CODE / "qwen4.litertlm"),
            backend=lite.Backend.GPU(),
            max_num_tokens=6144,
            max_num_images=0,
            cache_dir=":nocache",
        )

    def encode(self, rows):
        count = sum(len(self.engine.tokenize(row["content"])) + 24 for row in rows)
        return Rendered(rows, count)

    def stream(self, prompt, max_tokens=1536):
        lite = self.lite
        rows = prompt.rows
        thinking = lite.ThinkingConfig(enable_thinking=True, thinking_token_budget=384)
        with self.engine.create_conversation(
            system_message=rows[0]["content"],
            messages=rows[1:-1],
            tools=[],
            automatic_tool_calling=False,
            sampler_config=lite.SamplerConfig(top_k=1, temperature=0),
            thinking_config=thinking,
            max_output_tokens=max_tokens,
            enable_speculative_decoding=False,
        ) as conversation:
            # Buffer the typed response so malformed streaming chunks can never
            # appear as visible content. Structured reasoning channels are dropped.
            result = conversation.send_message(rows[-1], thinking_config=thinking)
            finish = result.finish_reason
            if finish not in {"stop", "length", "max_tokens", "max_tokens_reached"}:
                raise RuntimeError("LiteRT did not return a recognized finish event")
            text = lite_visible(result)
            count = len(self.engine.tokenize(text)) if text else 0
            yield text, "stop" if finish == "stop" else "length", count


if __name__ == "__main__":
    from pilot import base_worker

    profile = (CODE / "profile.txt").read_text().strip()
    base_worker.PREFERRED = profile
    base_worker.ADMITTED = {profile: (PROFILES[profile], "benchmark-only")}
    base_worker.DIRECT = frozenset({profile})
    base_worker.installed = lambda: [profile]
    base_worker.main(
        lambda _key: LiteTrial() if profile == "qwen4" else GgufTrial(profile)
    )
