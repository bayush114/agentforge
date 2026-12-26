"""Explicit formats for local chat. A repair preserves values or leaves the reply alone."""

import json
import math
import re
from dataclasses import dataclass

TYPES = {
    "integer": int,
    "number": (int, float),
    "string": str,
    "boolean": bool,
    "array": list,
    "object": dict,
    "null": type(None),
}
DIRECTIVE = re.compile(r"^Result schema: (.{1,1000})$", re.MULTILINE)


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate keys")
    return result


def finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("Nonfinite number")
    return value


def invalid_constant(_):
    raise ValueError("Nonfinite number")


def parse(text):
    return json.loads(
        text,
        object_pairs_hook=unique,
        parse_float=finite_float,
        parse_constant=invalid_constant,
    )


def directive_matches(question):
    # Ignore apparent directives inside user-supplied code blocks.
    inside = False
    for line in question.splitlines():
        if line.lstrip().startswith("```"):
            inside = not inside
        if not inside and (match := DIRECTIVE.fullmatch(line)):
            yield match[1]


@dataclass(frozen=True)
class Contract:
    fields: dict[str, str]
    positional: bool

    def values(self, value):
        if type(value) is dict and value.keys() == self.fields.keys():
            values = [value[key] for key in self.fields]
        elif self.positional and type(value) is list and len(value) == len(self.fields):
            values = value
        else:
            raise ValueError("Unexpected shape")
        for item, kind in zip(values, self.fields.values(), strict=True):
            expected = TYPES[kind]
            if isinstance(expected, tuple):
                if type(item) not in expected:
                    raise ValueError("Unexpected type")
            elif type(item) is not expected:
                raise ValueError("Unexpected type")
        return (
            values if self.positional else dict(zip(self.fields, values, strict=True))
        )

    def instruction(self):
        if self.positional:
            shape = "Use a JSON array of values, in the declared field order. Do not include the field names in the array."
        else:
            shape = "Use a JSON object with exactly the declared field names."
        return (
            f"Follow the user's Result schema. {shape} Put it on one line starting with Result: "
            "and no Markdown fence. Put any requested explanation on following lines. The schema is "
            "a format template, not facts. Do not guess when the evidence is insufficient."
        )


def contract(question):
    sources = list(directive_matches(question))
    if len(sources) != 1:
        return None
    try:
        source = sources[0]
        value = parse(source)
        positional = type(value) is list
        if positional:
            if not all(type(item) is dict and len(item) == 1 for item in value):
                return None
            pairs = [next(iter(item.items())) for item in value]
            fields = unique(pairs)
        else:
            fields = value
        if type(fields) is not dict or not 1 <= len(fields) <= 16:
            return None
        if not all(
            0 < len(key) <= 60
            and all(char.isprintable() for char in key)
            and type(kind) is str
            and kind in TYPES
            for key, kind in fields.items()
        ):
            return None
        return Contract(fields, positional)
    except (ValueError, RecursionError):
        return None


def normalize(answer, spec):
    """Accept a leading JSON value with optional prefix or fence and preserve evidence lines."""
    if len(answer) > 16000:
        return answer, "invalid"
    raw = answer.lstrip()
    first, _, rest = raw.partition("\n")
    inline = False
    if first.startswith("Result:"):
        source = first.removeprefix("Result:").strip()
        inline = source.startswith("`") and source.endswith("`")
        candidate = source[1:-1] if inline else source
    elif first.strip() in ("```json", "```"):
        fenced = re.fullmatch(r".*?\n(.*?)\n```[ \t]*(?:\n(.*))?", raw, re.DOTALL)
        if not fenced:
            return answer, "invalid"
        # Match the first closing fence. Reject additional values via the JSON parser.
        candidate, rest = fenced[1], fenced[2] or ""
    else:
        try:
            parse(raw)
        except (ValueError, RecursionError):
            candidate = first.strip()
        else:
            candidate, rest = raw, ""
    try:
        value = parse(candidate)
        payload = spec.values(value)
        if first.startswith("Result:") and not inline and type(value) is type(payload):
            return answer, "valid"
        rendered = "Result: " + json.dumps(payload, ensure_ascii=True, allow_nan=False)
        return rendered + ("\n" + rest if rest else ""), "normalized"
    except (ValueError, RecursionError):
        return answer, "invalid"
