"""Single in-process, pinned GGUF adapter. No server, subprocess or network."""

import atexit
import codecs
import ctypes as c
import datetime
import json
from pathlib import Path

MODELS = {
    "oss-native": ("gpt-oss-20b-MXFP4", "", True),
    "mix": ("Qwen3.6 35B A3B UD-IQ3_S", "", True),
    "gem12": ("Gemma 4 12B Q4_K_M", "<bos>", False),
    "qwen": ("Qwen3.5 9B Q4_K_M", "", False),
    "inkling": ("Inkling 2 Mini · UD-IQ4_XS", "", True),
}


def inkling_template(source):
    # The markers delimit training masks. Preserve their content and whitespace in Jinja.
    return source.replace("{%- generation -%}", "{%- if true -%}").replace(
        "{%- endgeneration -%}", "{%- endif -%}"
    )


def render(source, messages, bos, thinking=False):
    from jinja2.sandbox import ImmutableSandboxedEnvironment

    def reject(_message):
        raise ValueError("Unsupported conversation")

    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
    env.filters["tojson"] = lambda x, **k: json.dumps(x, ensure_ascii=False, **k)
    template = env.from_string(source)
    return template.render(
        messages=messages,
        tools=[],
        add_generation_prompt=True,
        enable_thinking=thinking,
        reasoning_effort="low",
        bos_token=bos,
        eos_token="<eos>",
        raise_exception=reject,
        strftime_now=lambda fmt: datetime.date.today().strftime(fmt),
    )


class OutputChannel:
    """The pinned templates use atomic special tokens. Only expose Harmony final messages."""

    def __init__(self, key, inkling_model_role=False):
        self.inkling = key == "inkling"
        self.model_role = inkling_model_role
        self.harmony = key in ("oss-native", "oss-metal")
        self.visible = not (self.harmony or self.inkling)
        self.stage = 0

    def accept(self, piece):
        if self.inkling:
            if piece == "<|message_model|>":
                self.model_role, self.visible = True, False
            elif piece == "<|content_text|>":
                self.visible = self.model_role
            elif piece == "<|end_message|>" or piece.startswith("<|message_"):
                self.model_role, self.visible = False, False
            elif piece.startswith("<|content_"):
                self.visible = False
            elif self.visible:
                return piece
        elif self.harmony:
            if piece == "<|channel|>":
                self.stage = 1
                self.visible = False
            elif self.stage == 1 and piece == "final":
                self.stage = 2
            elif self.stage == 2 and piece == "<|message|>":
                self.visible = True
                self.stage = 0
            elif piece in ("<|start|>", "<|end|>", "<|return|>", "<|call|>"):
                self.visible = False
                self.stage = 0
            else:
                self.stage = 0
                if self.visible:
                    return piece
        elif piece in ("<think>", "<|channel>"):
            self.visible = False
        elif piece in ("</think>", "<channel|>"):
            self.visible = True
        elif self.visible:
            return piece
        return ""


class Native:
    def __init__(self, key, directory: Path, phase=None):
        self.key = key
        key = {"oss-metal": "oss-native", "gem-compact": "gem12"}.get(key, key)
        _, self.bos, experts = MODELS[key]
        if phase is not None:
            phase("opening")
        lib = self.lib = c.CDLL(str(directory / "inference.dylib"))
        if phase is not None:
            callback = c.CFUNCTYPE(None, c.c_char_p)
            self.phase_callback = callback(lambda name: phase(name.decode("ascii")))
            lib.forge_phase_hook.argtypes = [callback]
            lib.forge_phase_hook.restype = None
            lib.forge_phase_hook(self.phase_callback)
        lib.forge_close.argtypes = []
        lib.forge_close.restype = None
        atexit.register(lib.forge_close)
        ints = c.POINTER(c.c_int32)
        lib.forge_load.argtypes = [c.c_char_p, c.c_int, c.c_int, c.c_int]
        lib.forge_template.argtypes = []
        lib.forge_template.restype = c.c_char_p
        lib.forge_tokenize.argtypes = [c.c_char_p, c.c_int, ints, c.c_int]
        lib.forge_step.argtypes = [ints, c.c_int, c.c_int, ints, c.c_char_p, c.c_int]
        self.capacity = 6144 if experts or self.key == "gem-compact" else 10240
        self.max_input = self.capacity - 1536
        if lib.forge_load(
            bytes(directory / (key + ".gguf")),
            8 if self.key in {"gem-compact", "inkling"} else 16,
            int(experts and self.key != "oss-metal"),
            self.capacity,
        ):
            raise RuntimeError("Cannot load model")
        self.template = lib.forge_template().decode()
        if self.key == "inkling":
            self.template = inkling_template(self.template)
            marker = b"<|message_model|>"
            role = (c.c_int32 * 8)()
            if lib.forge_tokenize(marker, len(marker), role, len(role)) != 1:
                raise RuntimeError("Unsupported Inkling role marker")
            self.inkling_role_token = role[0]

    def encode(self, messages):
        prompt = render(self.template, messages, self.bos).encode()
        if len(prompt) > 500000:
            raise ValueError("Request too large.")
        buf = (c.c_int32 * (len(prompt) + 32))()
        count = self.lib.forge_tokenize(prompt, len(prompt), buf, len(buf))
        if count <= 0:
            raise ValueError("Request too large.")
        return buf[:count]

    def stream(self, tokens, max_tokens=1536):
        if not tokens or len(tokens) > self.max_input:
            raise ValueError("Request too large. Shorten the conversation.")
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        pending = (c.c_int32 * len(tokens))(*tokens)
        buf = c.create_string_buffer(2048)
        inkling_role = self.key == "inkling" and tokens[-1] == self.inkling_role_token
        channel = OutputChannel(self.key, inkling_role) if self.key == "inkling" else OutputChannel(self.key)
        for i in range(max_tokens):
            nxt = c.c_int32()
            n = self.lib.forge_step(
                pending, len(pending), int(i == 0), c.byref(nxt), buf, len(buf)
            )
            if n < 0:
                raise RuntimeError("Decode failed")
            if n == 0:
                yield (
                    decoder.decode(b"", final=True) if channel.visible else "",
                    "stop",
                    i,
                )
                return
            piece = decoder.decode(buf.raw[:n])
            pending = (c.c_int32 * 1)(nxt.value)
            yield channel.accept(piece), None, i + 1
        yield "", "length", max_tokens
