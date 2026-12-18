"""Stage 1 verdict engine (§5.2, §7.4), local edition.

Replays every request under the baseline (twice, for noise) and the candidate
(once, plus two confirmation runs when it differs), compares behaviour with
the contract, and decides PASS / REVIEW_REQUIRED / BLOCKED / INCONCLUSIVE.
The same logic runs inside the Step Functions Compare and Decide states (#11).
"""

from __future__ import annotations

import json
import math
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from kasauti.compare.contract import MISSING, Contract, get_path
from kasauti.verify.evidence import edit_evidence
from kasauti.verify.local_replay import Behaviour, Handler, run_one, snapshot
from kasauti.verify.reads import changed_existing, read_paths

ORDER = {"PASS": 0, "REVIEW_REQUIRED": 1, "INCONCLUSIVE": 2, "BLOCKED": 3}
MAX_CONFIG_DEPTH = 64  # deeper than any real config; deeper input is refused before anything recurses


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
    probe_neighbourhood: bool = True  # §7.6: probe just next to recorded traffic for narrow bands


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


def request_id(req: dict[str, Any], i: int) -> str:
    return str(req.get("payment_id") or req.get("id") or i)


def verify(inp: VerifyInput, *, baseline_replays: Sequence[Behaviour] | None = None) -> Result:
    """Verify a candidate, optionally reusing a single-pass benchmark baseline."""
    if baseline_replays is not None and (inp.noise_runs or len(baseline_replays) != len(inp.corpus)):
        raise ValueError("Cached baseline requires one observation per request with noise runs disabled")
    depth = _depth(inp.candidate)
    if depth > MAX_CONFIG_DEPTH:
        reason = {"kind": "static", "id": "config-too-deep", "depth": depth, "effect": "BLOCKED",
                  "why": f"candidate config nests deeper than {MAX_CONFIG_DEPTH} levels; refused before replay"}
        res = Result("BLOCKED", [reason], [], [], [], [], len(inp.corpus))
        res.record = {"verdict": "BLOCKED", "reasons": [reason], "candidate_version": str(inp.candidate_version)}
        return res
    contract = inp.contract.with_intents(inp.change_request)
    base_leaves, cand_leaves = _leaves(inp.baseline), _leaves(inp.candidate)
    edited = sorted(set(changed_existing(base_leaves, cand_leaves))
                    | {p for p, _ in cand_leaves} - {p for p, _ in base_leaves})
    base_snap = snapshot(inp.profile, inp.baseline, inp.baseline_version)
    cand_snap = snapshot(inp.profile, inp.candidate, inp.candidate_version)

    def klass(r: dict[str, Any]) -> str:
        try:
            return str(inp.request_class(r))
        except Exception:  # a malformed request still counts, in its own class
            return "unclassified"

    class_size: Counter[str] = Counter(klass(r) for r in inp.corpus)
    transitions: dict[tuple[str, str, str, str], list[str]] = defaultdict(list)
    stricter: dict[tuple[str, Any, Any], int] = Counter()
    stricter_by_cls: dict[tuple[str, str], set[str]] = defaultdict(set)
    unhealthy_base = 0
    reasons: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []
    uncertainty: list[dict[str, Any]] = []
    inv_viol: dict[str, list[str]] = defaultdict(list)
    crashes: dict[str, list[str]] = defaultdict(list)
    noncritical: dict[str, list[str]] = defaultdict(list)
    changed_ids: set[str] = set()
    failing: set[str] = set()

    for i, req in enumerate(inp.corpus):
        rid, cls = request_id(req, i), klass(req)
        b1 = run_one(inp.handler, req, base_snap) if baseline_replays is None else baseline_replays[i]
        b2 = run_one(inp.handler, req, base_snap) if inp.noise_runs else b1
        c = run_one(inp.handler, req, cand_snap)
        b1, b2, c = _as_failure(b1), _as_failure(b2), _as_failure(c)

        if b1.exception and c.exception:
            # Both configs fail on this request: nothing to compare, and nothing verified.
            unhealthy_base += 1
            uncertainty.append({"kind": "baseline_unhealthy", "request": rid, "critical": True})
            continue
        if b1.exception and not c.exception:
            notes.append({"kind": "fixed_failure", "request": rid, "baseline": b1.exception})
            continue
        if c.exception and not b1.exception:
            confirmed = not b2.exception
            if inp.noise_runs:
                confirmed = confirmed and all(
                    run_one(inp.handler, req, cand_snap).exception == c.exception for _ in range(2)
                )
            if confirmed:
                crashes[c.exception].append(rid)
                failing.add(rid)
            else:
                uncertainty.append({"kind": "unstable_candidate", "request": rid, "critical": True})
            continue

        fields = [(f, get_path(b1.body, f.path), get_path(c.body, f.path)) for f in contract.fields]
        changes = {f.path: f.compare(old, new) for f, old, new in fields}
        cfg_b, cfg_c = inp.baseline, inp.candidate
        ctx_b = contract.context(req, b1.body, cfg_b)
        ctx_c = contract.context(req, c.body, cfg_c)
        violations = []
        for inv in contract.invariants:
            hb, hc = inv.check(ctx_b), inv.check(ctx_c)
            if hb is None:
                if hc is not True:
                    uncertainty.append({"kind": "invariant_unevaluable", "invariant": inv.id, "request": rid,
                                        "critical": True})
                continue
            if hb and hc is not True:  # an unevaluable candidate fails closed
                violations.append(inv)
        confirmations = []
        if inp.noise_runs and (violations or any(change != "same" for change in changes.values())):
            confirmations = [run_one(inp.handler, req, cand_snap) for _ in range(2)]

        for f, old, new in fields:
            if f.comparator != "ignore" and get_path(b1.body, f.path) != get_path(b2.body, f.path):
                if f.critical:
                    uncertainty.append({"kind": "nondeterministic_critical_field", "field": f.path, "request": rid})
                continue
            res = changes[f.path]
            if res == "same":
                continue
            if any(run.exception or get_path(run.body, f.path) != new for run in confirmations):
                uncertainty.append({"kind": "unstable_candidate", "field": f.path, "request": rid, "critical": f.critical})
                continue
            changed_ids.add(rid)
            if res == "stricter":
                stricter[(f.path, old, new)] += 1
                stricter_by_cls[(f.path, cls)].add(rid)
            elif f.critical and f.comparator in ("monotonic", "exact"):
                transitions[(f.path, _transition_key(old), _transition_key(new), cls)].append(rid)
            elif f.critical:  # numeric, set, pattern...: group by field, not by value
                transitions[(f.path, '"changed"', '"changed"', cls)].append(rid)
            else:
                noncritical[f.path].append(rid)

        for inv in violations:
            if (inv.check(contract.context(req, b2.body, cfg_b)) is not True
                or any(run.exception or inv.check(contract.context(req, run.body, cfg_c)) is True
                       for run in confirmations)):
                uncertainty.append({"kind": "unstable_candidate", "invariant": inv.id, "request": rid, "critical": True})
                continue
            inv_viol[inv.id].append(rid)
            failing.add(rid)

    n = len(inp.corpus)
    if n == 0:
        reasons.append({"kind": "coverage", "id": "no-recorded-requests", "effect": "INCONCLUSIVE",
                        "why": "no recorded requests to replay: nothing was verified"})
    for path in _non_finite(inp.candidate):
        reasons.append({"kind": "static", "id": "non-finite-number", "path": path, "effect": "BLOCKED",
                        "why": f"{path} is NaN or infinite; JSON cannot carry it and comparisons with it are always false"})
    for path, old, new in _type_changes(inp.baseline, inp.candidate):
        reasons.append({"kind": "static", "id": "type-changed", "path": path, "from": type(old).__name__,
                        "to": type(new).__name__, "effect": "BLOCKED",
                        "why": f"{path} was a number and is now {type(new).__name__}; the service may crash or "
                               "compare it differently on requests the corpus does not reach"})
    budget = float((contract.raw or {}).get("stricter_max_share", 0.05)) if isinstance(contract.raw, dict) else 0.05
    for (fld, cls), ids in sorted(stricter_by_cls.items()):
        share = len(ids) / max(class_size[cls], 1)
        covered = any(p.field == fld and p.authorized and any(t[0] != t[1] for t in p.transitions)
                      and p.max_share >= share for p in contract.permissions)
        if share > budget and not covered:
            reasons.append({"kind": "availability", "field": fld, "class": cls, "count": len(ids), "of": class_size[cls],
                            "effect": "BLOCKED", "examples": sorted(ids)[:5],
                            "why": f"stricter on {share:.1%} of {cls}, above the {budget:.0%} availability budget; "
                                   "declare and authorize the tightening as an intended change"})
            failing.update(ids)
    if inp.change_request and inp.change_request.get("force_review"):
        reasons.append({
            "kind": "policy",
            "id": "policy-weakened-after-proposal",
            "excluded_approvers": inp.change_request.get("excluded_approvers", []),
            "effect": "REVIEW_REQUIRED",
        })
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
    for (fld, before, after), per_cls in sorted(by_t.items(), key=lambda kv: -sum(map(len, kv[1].values()))):
        old, new = json.loads(before), json.loads(after)
        ids = [i for v in per_cls.values() for i in v]
        effect, why = _judge(contract, fld, old, new, per_cls, class_size, edited)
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

    crit_uncertain = {u["request"] for u in uncertainty if u["kind"] == "nondeterministic_critical_field" or u.get("critical")}
    verdict = "PASS"
    for r in reasons:
        if ORDER[r["effect"]] > ORDER[verdict]:
            verdict = r["effect"]
    if crit_uncertain and len(crit_uncertain) / max(n, 1) > 0.01 and verdict != "BLOCKED":
        verdict = "INCONCLUSIVE"
    if inp.probe_neighbourhood and verdict == "PASS" and n:
        from kasauti.generate.neighbourhood import probe
        found = probe(inp.handler, inp.profile, inp.baseline, inp.candidate, inp.corpus, contract)
        for f in found["findings"]:
            reasons.append({**f, "effect": "REVIEW_REQUIRED", "of": found["probes"],
                            "why": "seen only on generated probes next to recorded traffic, not on a recorded request; "
                                   "a human should confirm whether such requests occur"})
        if found["findings"]:
            verdict = "REVIEW_REQUIRED"
    reads = None
    if verdict == "PASS" and n:
        # A setting nobody reads replays as "no difference". That is not evidence it is safe:
        # hand it to a person instead of passing it.
        changed = changed_existing(base_leaves, cand_leaves)
        if changed:
            reads = read_paths(inp.handler, inp.profile, (inp.baseline, inp.candidate), inp.corpus)
            # Edits inside an authorized standing permission's scope were approved in advance by people.
            scoped = [p for p in contract.permissions if p.authorized and p.source == "standing" and p.config_paths]
            unread = [p for p in changed if not reads.exercised(p)
                      and not any(not s.outside_scope([p]) for s in scoped)]
            if unread:
                reasons.append({"kind": "coverage", "id": "unexercised-change", "paths": unread[:10],
                                "count": len(unread), "effect": "REVIEW_REQUIRED",
                                "why": "these settings changed but no replayed request read them, so replay "
                                       "cannot show their effect; a human should confirm"})
                verdict = "REVIEW_REQUIRED"

    res = Result(verdict, reasons, notes, uncertainty, sorted(failing), sorted(changed_ids), n)
    res.record = _record(inp, res, class_size)
    res.record.update(edit_evidence(inp, reads))
    return res


def _as_failure(b: Behaviour) -> Behaviour:
    """An explicit non-2xx status or a body that is not an object is a failure, like an exception."""
    if b.exception:
        return b
    if isinstance(b.status, int) and not 200 <= b.status < 300:
        return Behaviour(b.status, {}, f"HTTP {b.status}", b.config_reads)
    if not isinstance(b.body, dict):
        return Behaviour(b.status, {}, f"body is {type(b.body).__name__}", b.config_reads)
    return b


def _leaves(cfg: Any) -> list[tuple[str, Any]]:
    """Every (path, leaf) of a JSON-like value, without recursion."""
    out: list[tuple[str, Any]] = []
    stack: list[tuple[str, Any]] = [("", cfg)]
    while stack:
        path, v = stack.pop()
        if isinstance(v, dict):
            stack.extend((f"{path}.{k}" if path else str(k), x) for k, x in v.items())
        elif isinstance(v, list):
            stack.extend((f"{path}.{i}", x) for i, x in enumerate(v))
        else:
            out.append((path or "$", v))
    return out


def _depth(cfg: Any) -> int:
    best, stack = 0, [(cfg, 0)]
    while stack:
        v, d = stack.pop()
        best = max(best, d)
        if best > MAX_CONFIG_DEPTH:
            return best
        if isinstance(v, dict):
            stack.extend((x, d + 1) for x in v.values())
        elif isinstance(v, list):
            stack.extend((x, d + 1) for x in v)
    return best


def _non_finite(cfg: Any) -> list[str]:
    return sorted(p for p, v in _leaves(cfg) if isinstance(v, float) and not math.isfinite(v))


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _type_changes(base: Any, cand: Any) -> list[tuple[str, Any, Any]]:
    """Paths that hold a number in the baseline and a string, bool, list or object in the candidate.

    null is left to replay: it usually means "unset", and code that never reads the field is unaffected."""
    if not isinstance(cand, (dict, list)):
        return []
    out = []
    for path, old in _leaves(base):
        if not _is_number(old):
            continue
        node: Any = cand
        for k in path.split("."):
            if isinstance(node, dict) and k in node:
                node = node[k]
            elif isinstance(node, list) and k.isdigit() and int(k) < len(node):
                node = node[int(k)]
            else:
                node = MISSING
                break
        if node is not MISSING and node is not None and not _is_number(node):
            out.append((path, old, node))
    return sorted(out, key=lambda x: x[0])


def _j(v: Any) -> Any:
    return None if v is MISSING else v


def _transition_key(value: Any) -> str:
    return json.dumps(_j(value), sort_keys=True, separators=(",", ":"))


def _judge(contract: Contract, fld: str, old: Any, new: Any, per_cls: dict[str, list[str]],
           class_size: Counter[str], edited: list[str] | None = None) -> tuple[str, str]:
    for p in contract.permissions:
        if not p.covers(fld, old, new):
            continue
        if not p.authorized:
            return ("REVIEW_REQUIRED",
                    f"declared intended change {p.id} on a critical field awaits an independent authorizer")
        worst = max(len(ids) / class_size[c] for c, ids in per_cls.items())
        outside = p.outside_scope(edited or [])
        if worst <= p.max_share and outside:
            return ("REVIEW_REQUIRED",
                    f"{p.authorization or p.id} permits this change only for edits to "
                    f"{', '.join(p.config_paths or [])}; this change also edits {', '.join(outside[:3])}")
        if worst <= p.max_share:
            return "PASS", f"permitted by {p.authorization or p.id} (max {worst:.1%} of a class <= {p.max_share:.0%})"
        return "BLOCKED", f"{p.id} permits at most {p.max_share:.0%} of a class; observed {worst:.1%}"
    return "BLOCKED", "critical-field change that is not permitted"


def _record(inp: VerifyInput, res: Result, class_size: Counter[str]) -> dict[str, Any]:
    found = sum(r.get("count", r.get("requests", 0)) for r in res.reasons if r["effect"] == "BLOCKED")
    return {
        "run_id": f"run_{uuid.uuid4().hex[:12]}",
        "stage": "pre-deploy",
        "verdict": res.verdict,
        "reasons": res.reasons,
        "notes": res.notes,
        "versions": {"candidate": inp.candidate_version, "baseline": inp.baseline_version},
        "coverage": {"requests": res.n, "requests_by_class": dict(sorted(class_size.items())), "label": "MEASURED"},
        "uncertainty": res.uncertainty[:20],
        "blast": {"found": f"{found} of {res.n} replayed (targeted, not a rate)", "label": "MEASURED"},
    }
