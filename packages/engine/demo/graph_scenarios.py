"""Cross-config scenarios (SIMULATED configs, §7.10): N6 incompatibility, N7 change order.

`merchant-policies` (read by `score_payment` for per-merchant limits) keys its
overrides by merchant category. Every category it names must exist in
`risk-features`, by name or by a declared rename alias. Each profile can be
valid on its own while the pair is not.
"""

from __future__ import annotations

import copy
import itertools
from typing import Any

from demo.chillar_pay import data
from kasauti.compare.expr import evaluate
from kasauti.graph.planner import (
    Dependency,
    IncompatibilityMemory,
    ProfileVersion,
    check_order,
    plan_change_set,
    verify_snapshot,
)

RF, MP = "risk-features", "merchant-policies"
CATEGORY_KNOWN = Dependency(
    "merchant-category-known", MP, RF,
    "missing(consumer.category_overrides, provider.categories, "
    "provider.aliases if 'aliases' in provider else []) == []",
)
EDGES = (CATEGORY_KNOWN,)

N6_REMOVED = data.category_names()[3]          # dropped from risk-features in v43
N7_OLD = data.category_names()[5]              # renamed in both profiles
N7_NEW = "5999"


def merchant_policies(*categories: str) -> dict[str, Any]:
    return {"category_overrides": {c: {"max_amount": 50_000 if c == "5411" else 20_000} for c in categories}}


def rf_without(category: str) -> dict[str, Any]:
    v = copy.deepcopy(data.risk_features_v42())
    del v["categories"][category]
    return v


def rf_renamed(old: str, new: str, alias: bool) -> dict[str, Any]:
    v = copy.deepcopy(data.risk_features_v42())
    v["categories"][new] = v["categories"].pop(old)
    if alias:
        v["aliases"] = {old: new}               # expand: the old name still resolves
    return v


def _missing(versions: dict[str, ProfileVersion]) -> list[str]:
    return evaluate("missing(consumer.category_overrides, provider.categories, "
                    "provider.aliases if 'aliases' in provider else [])",
                    {"consumer": versions[MP].data, "provider": versions[RF].data})


def _names(versions: dict[str, ProfileVersion]) -> str:
    return ", ".join(f"{k} v{v.version}" for k, v in sorted(versions.items()))


# --------------------------------------------------------------------------- N6

def run_n6() -> dict[str, Any]:
    rf42 = ProfileVersion("42", data.risk_features_v42())
    rf43 = ProfileVersion("43", rf_without(N6_REMOVED))
    mp12 = ProfileVersion("12", merchant_policies("5411", N6_REMOVED))
    mp13 = ProfileVersion("13", merchant_policies("5411"))
    memory = IncompatibilityMemory()
    steps: list[dict[str, Any]] = []

    def step(label: str, snapshot: dict[str, ProfileVersion], run_id: str) -> None:
        v = verify_snapshot(snapshot, EDGES, memory, evidence=run_id)
        row = {"step": label, "snapshot": {k: x.version for k, x in snapshot.items()}, "verdict": v.verdict,
               "known": v.known, "evidence": list(v.evidence), "missing": _missing(snapshot),
               "facts": [f.__dict__ for f in v.incompatibilities]}
        steps.append(row)
        how = f"known-incompatible, evidence {', '.join(v.evidence)}" if v.known else (
            f"contract {CATEGORY_KNOWN.id} violated: {MP} names {row['missing']}, absent from {RF}; "
            f"remembered as {run_id}" if v.verdict == "BLOCKED" else "cross-config contracts hold")
        print(f"  {label:<72} {v.verdict}  ({how})")

    print(f"\n== N6 cross-config incompatibility (SIMULATED configs): {RF} v43 removes category {N6_REMOVED}")
    step("live prod snapshot", {RF: rf42, MP: mp12}, "run_n6_live")
    step(f"verify {RF} v43 with co-deployed {MP} v12", {RF: rf43, MP: mp12}, "run_n6_v43")
    step(f"verify {MP} v13 (drops {N6_REMOVED}) with {RF} v42", {RF: rf42, MP: mp13}, "run_n6_mp13")
    step(f"verify {RF} v43 with {MP} v13", {RF: rf43, MP: mp13}, "run_n6_v43b")
    step(f"later: roll {MP} back to v12 while {RF} v43 is live", {RF: rf43, MP: mp12}, "run_n6_rollback")
    return {"steps": steps, "remembered": len(memory.facts), "label": "SIMULATED configs; MEASURED verdicts"}


# --------------------------------------------------------------------------- N7

def all_orders(baseline: dict[str, ProfileVersion], changes: dict[str, ProfileVersion]) -> dict[str, str]:
    """Ground truth: every order, checked by brute force."""
    return {" -> ".join(o): check_order(baseline, changes, o, EDGES).verdict
            for o in itertools.permutations(sorted(changes))}


def run_n7() -> dict[str, Any]:
    baseline = {RF: ProfileVersion("42", data.risk_features_v42()),
                MP: ProfileVersion("12", merchant_policies("5411", N7_OLD))}
    changes = {RF: ProfileVersion("44", rf_renamed(N7_OLD, N7_NEW, alias=True)),
               MP: ProfileVersion("13", merchant_policies("5411", N7_NEW))}
    requested = (MP, RF)
    print(f"\n== N7 coordinated change order (SIMULATED configs): category {N7_OLD} renamed {N7_NEW} "
          f"in {RF} v44 (old name kept as an alias) and {MP} v13")
    asked = check_order(baseline, changes, requested, EDGES)
    if asked.verdict == "REFUSED":
        snap = dict(baseline) | {k: changes[k] for k in requested[:asked.failed_step]}
        print(f"  requested order {' -> '.join(requested)}: REFUSED at step {asked.failed_step}: "
              f"intermediate snapshot {_names(snap)} is live and {MP} names {_missing(snap)}, absent from {RF}")
    plan = plan_change_set(baseline, changes, EDGES)
    print(f"  planner: {plan.verdict}; safe order {' -> '.join(plan.order) or '(none)'}")
    truth = all_orders(baseline, changes)

    strict = {RF: ProfileVersion("44s", rf_renamed(N7_OLD, N7_NEW, alias=False)), MP: changes[MP]}
    strict_plan = plan_change_set(baseline, strict, EDGES)
    strict_truth = all_orders(baseline, strict)
    print(f"  variant, rename without an alias: planner {strict_plan.verdict}; no safe order exists "
          f"({len(strict_plan.incompatibilities)} incompatible intermediate snapshot(s)); deploy atomically "
          f"or add the alias first")
    print(f"  ground truth (every order checked): {truth}; strict variant: {strict_truth}")
    return {
        "requested": {"order": list(requested), "verdict": asked.verdict, "failed_step": asked.failed_step,
                      "snapshot": dict(asked.snapshot)},
        "plan": {"verdict": plan.verdict, "order": list(plan.order)},
        "ground_truth": truth,
        "strict_variant": {"verdict": strict_plan.verdict, "ground_truth": strict_truth,
                           "incompatibilities": [f.__dict__ for f in strict_plan.incompatibilities]},
        "label": "SIMULATED configs; MEASURED verdicts",
    }
