"""Stateful sequence replay (§7.12) and fault-plan replay (§7.13).

Sequences run against their own isolated in-memory store. Steps marked
idempotent are also delivered twice in a row. Final state is checked with
state invariants. Fault plans replay single requests with injected faults
and check the resilience contract (attempts, time to outcome, fail-safe).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from kasauti import io
from kasauti.configaccess import config_override
from kasauti.faults.plan import FaultPlan
from kasauti.sequences.store import Store, Table, Unsupported

Handler = Callable[[dict[str, Any], Any], dict[str, Any]]
Step = tuple[str, dict[str, Any]]


def reconstruct_sequences(events: Iterable[Step], correlation_key: str) -> list[list[Step]]:
    """Group chronological events by their explicit correlation key."""
    by_key: dict[str, list[Step]] = {}
    for service, request in events:
        key = request.get(correlation_key)
        if not isinstance(key, str) or not key:
            raise Unsupported(f"missing or invalid sequence correlation key: {correlation_key}")
        by_key.setdefault(key, []).append((service, request))
    return list(by_key.values())


@dataclass
class StateInvariant:
    id: str
    table: str
    key: str
    max: int
    filter: dict[str, Any] = field(default_factory=dict)
    category: str = "financial"

    def violations(self, store: Store) -> list[Any]:
        counts: dict[Any, int] = {}
        for it in store.table(self.table).scan():
            if all(it.get(k) == v for k, v in self.filter.items()):
                counts[it[self.key]] = counts.get(it[self.key], 0) + 1
        return [k for k, c in counts.items() if c > self.max]


@dataclass
class SeqOutcome:
    store: Store
    responses: list[dict[str, Any]]
    unsupported: str | None = None


def run_sequence(steps: list[tuple[str, dict[str, Any]]], handlers: dict[str, Handler], snapshot: dict[str, Any],
                 tables: dict[str, tuple[str, str | None]], idempotent: set[str]) -> SeqOutcome:
    store = Store({n: Table(k, s) for n, (k, s) in tables.items()})
    responses = []
    try:
        with config_override(snapshot), io.io_context(io.IOContext(store)):
            for service, req in steps:
                deliveries = 2 if service in idempotent else 1
                for _ in range(deliveries):
                    responses.append(handlers[service](req, None))
    except Unsupported as exc:
        return SeqOutcome(store, responses, str(exc))
    return SeqOutcome(store, responses)


def verify_sequences(sequences: list[list[tuple[str, dict[str, Any]]]], handlers: dict[str, Handler],
                     baseline: dict[str, Any], candidate: dict[str, Any], tables: dict[str, tuple[str, str | None]],
                     idempotent: set[str], invariants: list[StateInvariant]) -> dict[str, Any]:
    reasons, unsupported, single_diff = [], 0, 0
    viol: dict[str, int] = {}
    for seq in sequences:
        b = run_sequence(seq, handlers, baseline, tables, idempotent)
        c = run_sequence(seq, handlers, candidate, tables, idempotent)
        if b.unsupported or c.unsupported:
            unsupported += 1
            continue
        single_b = run_sequence(seq, handlers, baseline, tables, set())
        single_c = run_sequence(seq, handlers, candidate, tables, set())
        if [r["body"] for r in single_b.responses] != [r["body"] for r in single_c.responses]:
            single_diff += 1
        for inv in invariants:
            if set(inv.violations(c.store)) - set(inv.violations(b.store)):
                viol[inv.id] = viol.get(inv.id, 0) + 1
    for iid, n in viol.items():
        reasons.append({"kind": "state_invariant", "id": iid, "sequences": n, "of": len(sequences), "effect": "BLOCKED"})
    verdict = "BLOCKED" if reasons else ("INCONCLUSIVE" if unsupported or not sequences else "PASS")
    return {"verdict": verdict, "reasons": reasons, "unsupported": unsupported,
            "single_request_differences": single_diff, "sequences": len(sequences)}


def run_with_faults(handler: Handler, req: dict[str, Any], snapshot: dict[str, Any], plan: FaultPlan) -> dict[str, Any]:
    ctx = io.IOContext(Store(), faults=plan, request_id=str(req.get("payment_id", req.get("id", ""))))
    with config_override(snapshot), io.io_context(ctx):
        resp = handler(req, None)
    return {"body": resp["body"], "attempts": dict(ctx.attempts), "time_ms": ctx.clock_ms,
            "failed_dependencies": sorted(ctx.failed_dependencies)}


def verify_faults(handler: Handler, requests: list[dict[str, Any]], baseline: dict[str, Any],
                  candidate: dict[str, Any], plans: list[FaultPlan], resilience: dict[str, Any]) -> dict[str, Any]:
    reasons = []
    worst: dict[str, Any] = {}
    for plan in plans:
        bad: dict[str, int] = {}
        for req in requests:
            b = run_with_faults(handler, req, baseline, plan)
            c = run_with_faults(handler, req, candidate, plan)
            att_c, att_b = sum(c["attempts"].values()), sum(b["attempts"].values())
            metrics = {"baseline_attempts": att_b, "candidate_attempts": att_c,
                       "baseline_time_ms": b["time_ms"], "candidate_time_ms": c["time_ms"]}
            maxima = worst.setdefault(plan.id, {})
            for metric, value in metrics.items():
                maxima[metric] = max(value, maxima.get(metric, 0))
            allowed_on_failure = resilience["on_dependency_failure"]["decision_in"]
            unsafe_candidate = plan.dependency in c["failed_dependencies"] and c["body"].get("decision") not in allowed_on_failure
            unsafe_baseline = plan.dependency in b["failed_dependencies"] and b["body"].get("decision") not in allowed_on_failure
            checks = {
                "attempts_per_request_max": att_c > resilience["attempts_per_request_max"]
                and att_b <= resilience["attempts_per_request_max"],
                "time_to_outcome_ms_max": c["time_ms"] > resilience["time_to_outcome_ms_max"]
                and b["time_ms"] <= resilience["time_to_outcome_ms_max"],
                "fail_safe": unsafe_candidate and not unsafe_baseline,
            }
            for k, broken in checks.items():
                if broken:
                    bad[k] = bad.get(k, 0) + 1
        for k, n in bad.items():
            reasons.append({"kind": "resilience", "plan": plan.id, "check": k, "requests": n, "of": len(requests),
                            "effect": "BLOCKED", "evidence": "generated (fault plan)"})
    return {"verdict": "BLOCKED" if reasons else "PASS", "reasons": reasons, "worst": worst}
