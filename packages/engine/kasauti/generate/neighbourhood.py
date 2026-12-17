"""Neighbourhood probing (§7.6): look for behaviour changes just next to recorded traffic.

Recorded traffic can miss a narrow band that a change opens (a threshold moved
by 0.004 approves only payments whose score falls in that sliver). For every
config path the change touches, this takes recorded requests that hit that path
(any request field whose value names a path segment, e.g. a merchant category),
nudges their numeric fields along a fixed ladder, and replays each variant under
both configs. Nothing here is random: same inputs, same probes.

A difference found only on probes is never BLOCKED by itself (generated
requests may be unrealistic). It is REVIEW_REQUIRED with the probe that shows
it, unless the change already blocks for a recorded reason. Stricter moves on a
monotonic field are ignored, like in the main replay.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from kasauti.compare.contract import Contract, get_path
from kasauti.diff.units import diff
from kasauti.verify.local_replay import run_one, snapshot

FACTORS = (0.01, 0.1, 0.5, 0.8, 0.9, 0.95, 0.98, 1.02, 1.05, 1.1, 1.25, 1.5, 2, 3, 5, 10, 30, 100)
STEPS = (-10, -5, -3, -2, -1, 1, 2, 3, 4, 5, 6, 8, 10, 15)
PER_KEY = 12
MAX_PROBES = 20000


def _numeric_leaves(req: Any, path: tuple[str, ...] = ()) -> Iterable[tuple[tuple[str, ...], float]]:
    if isinstance(req, dict):
        for k, v in req.items():
            yield from _numeric_leaves(v, path + (k,))
    elif isinstance(req, (int, float)) and not isinstance(req, bool):
        yield path, req


def _set(req: dict[str, Any], path: tuple[str, ...], value: Any) -> dict[str, Any]:
    out = dict(req)
    node = out
    for p in path[:-1]:
        node[p] = dict(node[p])
        node = node[p]
    node[path[-1]] = value
    return out


def _variants(req: dict[str, Any]) -> Iterable[dict[str, Any]]:
    for path, v in _numeric_leaves(req):
        if isinstance(v, int):
            for s in STEPS:
                if v + s >= 0:
                    yield _set(req, path, v + s)
        for f in FACTORS:
            yield _set(req, path, round(v * f, 2) if isinstance(v, float) else max(0, round(v * f)))


def _touched_keys(baseline: Any, candidate: Any) -> set[str]:
    keys: set[str] = set()
    for u in diff(baseline, candidate):
        keys.update(str(p) for p in u.path)
    return keys


def probe(handler, profile: str, baseline: Any, candidate: Any, corpus: list[dict[str, Any]],
          contract: Contract) -> dict[str, Any]:
    """Return {"probes": n, "findings": [...]} for unpermitted critical changes seen only near recorded traffic."""
    keys = _touched_keys(baseline, candidate)
    if not keys:
        return {"probes": 0, "findings": []}
    seeds: dict[str, list[dict[str, Any]]] = {}
    for req in corpus:
        if not isinstance(req, dict):
            continue
        hits = {str(v) for v in req.values() if isinstance(v, (str, int)) and not isinstance(v, bool)} & keys
        for k in hits:
            if len(seeds.setdefault(k, [])) < PER_KEY:
                seeds[k].append(req)
    if not seeds:  # a global change (a rule, a default): probe a spread of the corpus
        seeds["*"] = corpus[:: max(1, len(corpus) // PER_KEY)][:PER_KEY]
    base_snap, cand_snap = snapshot(profile, baseline, "base"), snapshot(profile, candidate, "cand")
    critical = [f for f in contract.fields if f.critical and f.comparator != "ignore"]
    findings: dict[tuple[str, Any, Any], dict[str, Any]] = {}
    n = 0
    for reqs in seeds.values():
        for req in reqs:
            for var in _variants(req):
                if n >= MAX_PROBES:
                    break
                n += 1
                b = run_one(handler, var, base_snap)
                if b.exception or b.status not in (None, 200):
                    continue  # the probe itself is not a valid request for the baseline
                c = run_one(handler, var, cand_snap)
                if c.exception:
                    key = ("crash", c.exception, None)
                    findings.setdefault(key, {"kind": "probe", "field": None, "from": None, "to": c.exception,
                                              "count": 0, "example": var})["count"] += 1
                    continue
                for f in critical:
                    old, new = get_path(b.body, f.path), get_path(c.body, f.path)
                    res = f.compare(old, new)
                    if res in ("same", "stricter"):
                        continue
                    po, pn = (old, new) if f.comparator in ("monotonic", "exact") else ("changed", "changed")
                    if any(p.covers(f.path, po, pn) and p.authorized for p in contract.permissions):
                        continue
                    key = (f.path, repr(old), repr(new))
                    findings.setdefault(key, {"kind": "probe", "field": f.path, "from": old, "to": new,
                                              "count": 0, "example": var})["count"] += 1
    return {"probes": n, "findings": list(findings.values())}
