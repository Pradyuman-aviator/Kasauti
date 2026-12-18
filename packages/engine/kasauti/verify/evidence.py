"""Bounded edit evidence. Never copy configuration subtrees or arbitrary values."""

import math
import re

from kasauti.diff.units import diff

_IDENTIFIER = re.compile(r"[\w.$\\:/-]{1,128}")
_SENSITIVE = re.compile(r"secret|passw(or)?d|token|credential|api[_-]?key|private|authorization|cookie", re.I)
_PUBLIC_NUMBER = re.compile(r"categories\.\d+\.(decline_threshold|step_up_threshold|mdr_rate)")


def identifier(value):
    return isinstance(value, str) and bool(_IDENTIFIER.fullmatch(value)) and not _SENSITIVE.search(value)


def edit_projection(edit):
    field = edit.get("field")
    if not identifier(field) or edit.get("kind") not in ("add", "remove", "change"):
        return None
    coverage = edit.get("coverage")
    out = {"field": field, "kind": edit["kind"],
           "coverage": coverage if coverage in ("exercised", "unexercised") else "unknown"}
    if _PUBLIC_NUMBER.fullmatch(field):
        for key in ("from", "to"):
            value = edit.get(key)
            if type(value) in (int, float) and abs(value) < 1e12 and math.isfinite(value):
                out[key] = value
    return out


def edit_evidence(inp, reads):
    units = diff(inp.baseline, inp.candidate)
    edits = []
    for unit in units[:32]:
        field = unit.id
        coverage = "unknown"
        subtree = any(isinstance(value, (dict, list)) for value in (unit.old, unit.new))
        if reads is not None and "\\" not in field and not subtree:
            coverage = "exercised" if reads.exercised(field) else "unexercised"
        edit = edit_projection({"field": field, "kind": unit.kind, "from": unit.old,
                                "to": unit.new, "coverage": coverage})
        if edit:
            edits.append(edit)
    return {"edits": edits, "edits_partial": len(edits) != len(units)}
