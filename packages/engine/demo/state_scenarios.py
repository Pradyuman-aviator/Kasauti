"""N18 (duplicate payment through a sequence) and N19 (retry amplification). SIMULATED."""

from __future__ import annotations

from typing import Any

from demo.chillar_pay import data, fraud_check, payment_callback
from kasauti.faults.plan import FaultPlan
from kasauti.sequences.replay import StateInvariant, reconstruct_sequences, verify_faults, verify_sequences

TABLES = {"ledger": ("payment_id", "entry_id")}
ONE_CREDIT = StateInvariant("one-credit-per-payment", "ledger", "payment_id", 1, {"type": "CREDIT"})


def snap(profile: str, cfg: dict[str, Any], v: Any) -> dict[str, Any]:
    return {profile: {"version": v, "data": cfg}}


def n18(n: int = 200) -> dict[str, Any]:
    events = (("payment_callback", {"payment_id": r["payment_id"], "amount": r["amount"]}) for r in data.traffic(n))
    seqs = reconstruct_sequences(events, "payment_id")
    return verify_sequences(seqs, {"payment_callback": payment_callback.handler},
                            snap("ledger", {"dedupe_window_s": 600}, 7), snap("ledger", {"dedupe_window_s": 0}, 8),
                            TABLES, {"payment_callback"}, [ONE_CREDIT])


RESILIENCE = {"attempts_per_request_max": 6, "time_to_outcome_ms_max": 2500,
              "on_dependency_failure": {"decision_in": ["DECLINE", "QUEUE"]}}
PLANS = [FaultPlan("risk-model-timeouts", "risk-model", "timeout"),
         FaultPlan("risk-model-throttle", "risk-model", "throttling", share=0.5, seed=3)]


def n19(n: int = 50) -> dict[str, Any]:
    reqs = [{"payment_id": r["payment_id"], "score_hint": 0.2} for r in data.traffic(n)]
    base = {"risk_model": {"attempts": 1, "timeout_ms": 300, "backoff_ms": 100}}
    cand = {"risk_model": {"attempts": 3, "timeout_ms": 300, "backoff_ms": 100}}
    return verify_faults(fraud_check.handler, reqs, snap("resilience", base, 4), snap("resilience", cand, 5),
                         PLANS, RESILIENCE)


def run_n18() -> dict[str, Any]:
    r = n18()
    print(f"\n== N18 ledger.dedupe_window_s 600 -> 0 (SIMULATED): {r['verdict']}")
    for x in r["reasons"]:
        print(f"  [{x['effect']}] state invariant {x['id']} broken in {x['sequences']} of {x['of']} sequences "
              f"(duplicate callback delivered)")
    print(f"  single-request replay saw {r['single_request_differences']} differences: only the sequence catches it")
    return r


def run_n19() -> dict[str, Any]:
    r = n19()
    print(f"\n== N19 risk_model.attempts 1 -> 3 under fault plans (SIMULATED, generated evidence): {r['verdict']}")
    for x in r["reasons"]:
        print(f"  [{x['effect']}] plan {x['plan']}: {x['check']} broken on {x['requests']} of {x['of']} requests")
    for pid, w in r["worst"].items():
        print(f"  {pid}: attempts per request {w['baseline_attempts']} -> {w['candidate_attempts']}, "
              f"time to outcome {w['baseline_time_ms']} ms -> {w['candidate_time_ms']} ms")
    return r


def n14(policy_candidate=None) -> dict[str, Any]:
    import json
    from pathlib import Path

    from demo.chillar_pay import admin_authorizer as aa
    from kasauti.compare.contract import Contract
    from kasauti.generate.counterfactual import generate, metamorphic_cases, verify_generated
    from kasauti.verify.engine import VerifyInput, verify

    contract = Contract.load(Path(__file__).parent / "chillar_pay" / "contracts" / "access-policy.yaml")
    inp = VerifyInput(handler=aa.handler, profile="access-policy", baseline=aa.policy_v1(),
                      candidate=policy_candidate or aa.policy_v2_contractor(), corpus=aa.recorded_traffic(),
                      contract=contract, baseline_version=1, candidate_version=2)
    recorded = verify(inp)
    domain = contract.raw["request_domain"]
    added_roles = sorted(inp.candidate["roles"].keys() - inp.baseline["roles"].keys())

    def change_role(role):
        return lambda request: {**request, "role": role}

    property_cases = generate(domain, limit=24, seed=14)
    transformed = metamorphic_cases(inp.corpus[:3], map(change_role, added_roles), limit=12)
    counterfactuals = generate(domain, {"role": added_roles})
    unique = {}
    for case in [*transformed, *property_cases, *counterfactuals]:
        key = json.dumps({k: v for k, v in case.items() if k != "id"}, sort_keys=True)
        unique.setdefault(key, case)
    gen = verify_generated(inp, list(unique.values()))
    return {"recorded_verdict": recorded.verdict, **gen}


def run_n14() -> dict[str, Any]:
    r = n14()
    print("\n== N14 access-policy adds role contractor with regions ['*'] (SIMULATED)")
    print(f"  recorded traffic only: {r['recorded_verdict']} (no recorded request uses the new role)")
    print(f"  generated: {r['generated']} requests, {r['valid']} meet the preconditions, "
          f"{r['discarded_invalid']} discarded")
    print(f"  with generated counterexamples: {r['verdict']}")
    for b in r["blocking"]:
        print(f"  [BLOCKED] {b['id']} broken on {b['requests']} generated requests; minimal counterexample: "
              f"{ {k: v for k, v in b['counterexample'].items() if k != 'id'} }")
        print(f"            four conditions: {b['conditions']}")
    return r
