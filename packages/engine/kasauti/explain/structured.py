"""Shared response constraints for advisory model calls."""

import re

_NUMBER = re.compile(r"(?<![\w.])[+-]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?%?")


def _numbers(text):
    return {tok.replace(",", "") for tok in _NUMBER.findall(text)}


def ungrounded_numbers(summary, source):
    seen = _numbers(" ".join(str(v) for v in summary.values()))
    return sorted(seen - _numbers(source))


def object_schema(**fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


STRING = {"type": "string"}


def steps_schema(topics, *, cited=False):
    fields = {"topic": {"type": "string", "enum": list(topics)}, "text": STRING}
    if cited:
        fields["cites"] = {"type": "array", "items": STRING}
    return {"type": "array", "minItems": len(topics), "maxItems": len(topics), "items": object_schema(**fields)}


def short(value):
    return isinstance(value, str) and 0 < len(value.split()) <= 60 and len(value) <= 500


def valid_steps(steps, topics, ids=None):
    if not isinstance(steps, list) or len(steps) != len(topics):
        return False
    keys = {"topic", "text"} if ids is None else {"topic", "text", "cites"}
    for step, topic in zip(steps, topics, strict=True):
        if not isinstance(step, dict) or set(step) != keys or step["topic"] != topic or not short(step["text"]):
            return False
        if ids is not None and not valid_cites(step["cites"], ids):
            return False
    return True


def valid_cites(cites, ids):
    return isinstance(cites, list) and 1 <= len(cites) <= 8 and all(isinstance(c, str) and c in ids for c in cites)
