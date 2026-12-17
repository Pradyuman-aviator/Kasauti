"""Generated requests and the four conditions under which they may block (§7.6).

Requests are generated from the contract's request domain, including values
that only appear in the candidate config (counterfactuals: a new role, a new
category). Each generated request must satisfy every precondition. A finding
seen only on generated requests is BLOCKED only if all four hold:

1. valid input: every request precondition holds;
2. reliable execution: no crash in the baseline and no unsupported interface;
3. reproducible: the violation holds in 3 of 3 runs and survives shrinking;
4. hard contract: a non-overridable invariant in category security, financial
   or correctness with blocks_on_generated: true.

Otherwise it is REVIEW_REQUIRED and points to the request.
"""

from __future__ import annotations

import dataclasses
import itertools
import math
import random
from collections.abc import Callable, Iterable
from copy import deepcopy
from typing import Any

from kasauti.compare.expr import evaluate
from kasauti.verify.engine import VerifyInput, request_id, verify
from kasauti.verify.local_replay import run_one, snapshot

HARD = {"security", "financial", "correctness"}


def generate(domain: dict[str, list[Any]], candidate_values: dict[str, list[Any]] | None = None,
             limit: int = 500, *, seed: int | None = None) -> list[dict[str, Any]]:
    """Enumerate a bounded product, or sample it without replacement for property tests."""
    if limit < 0:
        raise ValueError("Generation limit must be nonnegative")
    dims = {k: list(v) for k, v in domain.items()}
    for k, vals in (candidate_values or {}).items():
        combined = []
        for value in dims.get(k, []) + vals:
            if value not in combined:
                combined.append(value)
        dims[k] = combined
    keys = sorted(dims)
    choices = [dims[key] for key in keys]
    if seed is None:
        combos = itertools.islice(itertools.product(*choices), limit)
        return [{"id": f"gen_{i:04d}", **dict(zip(keys, values, strict=True))} for i, values in enumerate(combos)]

    size = math.prod(map(len, choices))
    rng = random.Random(seed)
    chosen: dict[int, None] = {}
    for upper in range(max(0, size - limit), size):
        index = rng.randrange(upper + 1)
        chosen[upper if index in chosen else index] = None
    requests = []
    for index in chosen:
        offset = index
        request = {}
        for key in reversed(keys):
            offset, position = divmod(offset, len(dims[key]))
            request[key] = deepcopy(dims[key][position])
        requests.append({**request, "id": f"property_{index}"})
    return requests


def metamorphic_cases(
    seeds: Iterable[dict[str, Any]],
    transforms: Iterable[Callable[[dict[str, Any]], dict[str, Any]]],
    *,
    limit: int = 500,
) -> list[dict[str, Any]]:
    """Transform seed requests independently for checking contract invariants."""
    if limit < 0:
        raise ValueError("Generation limit must be nonnegative")
    variants = tuple(transforms)
    if not variants:
        return []
    changes = (transform(deepcopy(seed)) for seed in seeds for transform in variants)
    return [{**case, "id": f"metamorphic_{i}"} for i, case in enumerate(itertools.islice(changes, limit))]


def preconditions_hold(req: dict[str, Any], preconditions: list[str], domain: dict[str, Any]) -> bool:
    ctx = {**domain, **req}
    try:
        return all(bool(evaluate(p, ctx)) for p in preconditions)
    except Exception:
        return False


def shrink(req: dict[str, Any], fails: Any, valid: Any = lambda r: True) -> dict[str, Any]:
    """Drop fields while the request still fails AND still meets every precondition."""
    cur = dict(req)
    for k in [k for k in req if k not in ("id",)]:
        trial = {kk: vv for kk, vv in cur.items() if kk != k}
        try:
            if valid(trial) and fails(trial):
                cur = trial
        except Exception:
            continue
    return cur


def verify_generated(inp: VerifyInput, generated: list[dict[str, Any]]) -> dict[str, Any]:
    raw = inp.contract.raw
    pre = raw.get("request_preconditions") or []
    domain = raw.get("request_domain") or {}
    valid = [g for g in generated if preconditions_hold(g, pre, domain)]
    invalid = len(generated) - len(valid)
    res = verify(dataclasses.replace(inp, corpus=valid))
    hard_ids = {i.id for i in inp.contract.invariants if i.category in HARD and not i.overridable
                and i.blocks_on_generated}
    blocking, review = [], []
    examples: dict[str, list[dict[str, Any]]] = {}
    for index, request in enumerate(valid):
        examples.setdefault(request_id(request, index), []).append(request)
    base_snap = snapshot(inp.profile, inp.baseline, inp.baseline_version)
    cand_snap = snapshot(inp.profile, inp.candidate, inp.candidate_version)
    for r in res.reasons:
        if r["kind"] == "contract" and r["id"] in hard_ids:
            inv = next(i for i in inp.contract.invariants if i.id == r["id"])

            def baseline_holds(req, inv=inv):
                base = run_one(inp.handler, req, base_snap)
                return base.exception is None and inv.holds(inp.contract.context(req, base.body, inp.baseline))

            def violates(req, inv=inv):
                c = run_one(inp.handler, req, cand_snap)
                return c.exception is None and not inv.holds(inp.contract.context(req, c.body, inp.candidate))

            def reproduces(req):
                return baseline_holds(req) and all(violates(req) for _ in range(3))

            minimal = examples[r["examples"][0]][0]
            reliable, stable = baseline_holds(minimal), False
            for example_id in dict.fromkeys(r["examples"]):
                for ex in examples[example_id]:
                    if not reproduces(ex):
                        continue
                    trial = shrink(ex, reproduces, lambda q: preconditions_hold(q, pre, domain))
                    reliable = baseline_holds(trial)
                    stable = reliable and all(violates(trial) for _ in range(3))
                    if stable:
                        minimal = trial
                        break
                if stable:
                    break
            entry = {**r, "evidence": "generated counterexample", "counterexample": minimal,
                     "effect": "BLOCKED" if stable else "REVIEW_REQUIRED",
                     "conditions": {"valid_input": True, "reliable_execution": reliable, "reproducible": stable,
                                    "hard_contract": True}}
            (blocking if reliable and stable else review).append(entry)
        elif r["effect"] != "PASS":
            review.append({**r, "evidence": "generated", "effect": "REVIEW_REQUIRED"})
    for uncertain in res.uncertainty:
        review.append({**uncertain, "evidence": "generated", "effect": "REVIEW_REQUIRED"})
    verdict = "BLOCKED" if blocking else ("REVIEW_REQUIRED" if review else "PASS")
    return {"verdict": verdict, "blocking": blocking, "review": review, "generated": len(generated),
            "valid": len(valid), "discarded_invalid": invalid}
