"""Stage 1 verdict engine (§5.2, §7.4), local edition.

Replays every request under the baseline (twice, for noise) and the candidate
(once, plus two confirmation runs when it differs), compares behaviour with
the contract, and decides PASS / REVIEW_REQUIRED / BLOCKED / INCONCLUSIVE.
The same logic runs inside the Step Functions Compare and Decide states (#11).
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from kasauti.compare.contract import MISSING, Contract, get_path
from kasauti.verify.local_replay import Behaviour, Handler, run_one, snapshot

ORDER = {"PASS": 0, "REVIEW_REQUIRED": 1, "INCONCLUSIVE": 2, "BLOCKED": 3}


@dataclass
class VerifyInput:
    handler: Handler
    profile: str
    baseline: dict[str, Any]
    candidate: dict[str, Any]
    corpus: list[dict[str, Any]]
    contract: Contract
    change_request: dict[str, Any] | None = None
    request_class: Callable[[dict[str, Any]], str] = lambda r: "default"
    baseline_version: Any = "baseline"
    candidate_version: Any = "candidate"
    noise_runs: bool = True


@dataclass
class Result:
    verdict: str
    reasons: list[dict[str, Any]]
    notes: list[dict[str, Any]]
    uncertainty: list[dict[str, Any]]
    failing_ids: list[str]
    changed_ids: list[str]
    n: int
    record: dict[str, Any] = field(default_factory=dict)

    @property
    def blocking(self) -> bool:
        return self.verdict == "BLOCKED"


def _id(req: dict[str, Any], i: int) -> str:
    return str(req.get("payment_id") or req.get("id") or i)


def verify(inp: VerifyInput, *, baseline_replays: Sequence[Behaviour] | None = None) -> Result:
    """Verify a candidate, optionally reusing a single-pass benchmark baseline."""
    if baseline_replays is not None and (inp.noise_runs or len(baseline_replays) != len(inp.corpus)):
        raise ValueError("Cached baseline requires one observation per request with noise runs disabled")
    contract = inp.contract.with_intents(inp.change_request)
    base_snap = snapshot(inp.profile, inp.baseline, inp.baseline_version)
    cand_snap = snapshot(inp.profile, inp.candidate, inp.candidate_version)

    class_size: Counter[str] = Counter(inp.request_class(r) for r in inp.corpus)
    transitions: dict[tuple[str, Any, Any, str], list[str]] = defaultdict(list)
    stricter: dict[tuple[str, Any, Any], int] = Counter()
    reasons: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []
    uncertainty: list[dict[str, Any]] = []
    inv_viol: dict[str, list[str]] = defaultdict(list)
    crashes: dict[str, list[str]] = defaultdict(list)
    noncritical: dict[str, list[str]] = defaultdict(list)
    changed_ids: set[str] = set()
    failing: set[str] = set()

    for i, req in enumerate(inp.corpus):
        rid, cls = _id(req, i), inp.request_class(req)
        b1 = run_one(inp.handler, req, base_snap) if baseline_replays is None else baseline_replays[i]
        b2 = run_one(inp.handler, req, base_snap) if inp.noise_runs else b1
        c = run_one(inp.handler, req, cand_snap)

        if c.exception and not b1.exception:
            crashes[c.exception].append(rid)
            failing.add(rid)
            continue

        noisy = {f.path for f in contract.fields if get_path(b1.body, f.path) != get_path(b2.body, f.path)}
        differs = any(get_path(b1.body, f.path) != get_path(c.body, f.path) for f in contract.fields
                      if f.comparator != "ignore")
        if differs and inp.noise_runs:
            c2, c3 = run_one(inp.handler, req, cand_snap), run_one(inp.handler, req, cand_snap)
            if not (c.body == c2.body == c3.body):
                uncertainty.append({"kind": "unstable_candidate", "request": rid})
                continue

        for f in contract.fields:
            if f.path in noisy:
                if f.critical:
                    uncertainty.append({"kind": "nondeterministic_critical_field", "field": f.path, "request": rid})
                continue
            old, new = get_path(b1.body, f.path), get_path(c.body, f.path)
            res = f.compare(old, new)
            if res == "same":
                continue
            changed_ids.add(rid)
            if res == "stricter":
                stricter[(f.path, old, new)] += 1
            elif f.critical and f.comparator in ("monotonic", "exact"):
                transitions[(f.path, _j(old), _j(new), cls)].append(rid)
            elif f.critical:  # numeric, set, pattern...: group by field, not by value
                transitions[(f.path, "changed", "changed", cls)].append(rid)
            else:
                noncritical[f.path].append(rid)

        cfg_b, cfg_c = inp.baseline, inp.candidate
        ctx_b = contract.context(req, b1.body, cfg_b)
        ctx_c = contract.context(req, c.body, cfg_c)
        for inv in contract.invariants:
            if not inv.holds(ctx_c) and inv.holds(ctx_b):
                inv_viol[inv.id].append(rid)
                failing.add(rid)

    n = len(inp.corpus)
    for cid, ids in crashes.items():
        reasons.append({"kind": "crash", "signature": cid, "requests": len(ids), "of": n, "examples": ids[:5],
                        "effect": "BLOCKED"})
    for iid, ids in inv_viol.items():
        reasons.append({"kind": "contract", "id": iid, "requests": len(ids), "of": n, "examples": ids[:5],
                        "effect": "BLOCKED"})

    # group transitions over classes to judge permissions per class
    by_t: dict[tuple[str, Any, Any], dict[str, list[str]]] = defaultdict(dict)
    for (fld, old, new, cls), ids in transitions.items():
        by_t[(fld, old, new)][cls] = ids
    for (fld, old, new), per_cls in sorted(by_t.items(), key=lambda kv: -sum(map(len, kv[1].values()))):
        ids = [i for v in per_cls.values() for i in v]
        effect, why = _judge(contract, fld, old, new, per_cls, class_size)
        entry = {"kind": "behaviour", "field": fld, "from": old, "to": new, "count": len(ids), "of": n,
                 "examples": ids[:5], "effect": effect, "why": why}
        (notes if effect == "PASS" else reasons).append(entry)
        if effect == "BLOCKED":
            failing.update(ids)
    for (fld, old, new), cnt in stricter.items():
        notes.append({"kind": "behaviour", "field": fld, "from": _j(old), "to": _j(new), "count": cnt, "of": n,
                      "effect": "PASS", "why": "stricter, allowed by the monotonic comparator"})
    for fld, ids in noncritical.items():
        share = len(ids) / max(n, 1)
        effect = "REVIEW_REQUIRED" if share > 0.01 else "PASS"
        (reasons if effect != "PASS" else notes).append(
            {"kind": "behaviour", "field": fld, "count": len(ids), "of": n, "effect": effect,
             "why": "non-critical difference" + (" above the 1% review threshold" if effect != "PASS" else "")})

    crit_uncertain = [u for u in uncertainty if u["kind"] == "nondeterministic_critical_field"]
    verdict = "PASS"
    for r in reasons:
        if ORDER[r["effect"]] > ORDER[verdict]:
            verdict = r["effect"]
    if crit_uncertain and len(crit_uncertain) / max(n, 1) > 0.01 and verdict != "BLOCKED":
        verdict = "INCONCLUSIVE"

    res = Result(verdict, reasons, notes, uncertainty, sorted(failing), sorted(changed_ids), n)
    res.record = _record(inp, res)
    return res


def _j(v: Any) -> Any:
    return None if v is MISSING else v


def _judge(contract: Contract, fld: str, old: Any, new: Any, per_cls: dict[str, list[str]],
           class_size: Counter[str]) -> tuple[str, str]:
    for p in contract.permissions:
        if not p.covers(fld, old, new):
            continue
        if not p.authorized:
            return ("REVIEW_REQUIRED",
                    f"declared intended change {p.id} on a critical field awaits an independent authorizer")
        worst = max(len(ids) / class_size[c] for c, ids in per_cls.items())
        if worst <= p.max_share:
            return "PASS", f"permitted by {p.authorization or p.id} (max {worst:.1%} of a class <= {p.max_share:.0%})"
        return "BLOCKED", f"{p.id} permits at most {p.max_share:.0%} of a class; observed {worst:.1%}"
    return "BLOCKED", "critical-field change that is not permitted"


def _record(inp: VerifyInput, res: Result) -> dict[str, Any]:
    found = sum(r.get("count", r.get("requests", 0)) for r in res.reasons if r["effect"] == "BLOCKED")
    return {
        "run_id": f"run_{uuid.uuid4().hex[:12]}",
        "stage": "pre-deploy",
        "verdict": res.verdict,
        "reasons": res.reasons,
        "notes": res.notes,
        "versions": {"candidate": inp.candidate_version, "baseline": inp.baseline_version},
        "uncertainty": res.uncertainty[:20],
        "blast": {"found": f"{found} of {res.n} replayed (targeted, not a rate)", "label": "MEASURED"},
    }
