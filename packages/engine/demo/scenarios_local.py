"""Run demo scenarios locally (no AWS). `python -m kasauti.cli demo N1`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from demo.chillar_pay import data, price_quote, score_payment
from demo.chillar_pay.change_requests import V43_CHANGE_REQUEST
from kasauti.compare.contract import Contract
from kasauti.verify.engine import VerifyInput, verify

CONTRACTS = Path(__file__).parent / "chillar_pay" / "contracts"


def n1_input(n: int = 2000) -> VerifyInput:
    v42 = data.risk_features_v42()
    return VerifyInput(
        handler=score_payment.handler, profile="risk-features", baseline=v42,
        candidate=data.risk_features_v43(v42), corpus=data.traffic(n),
        contract=Contract.load(CONTRACTS / "risk-features.yaml"),
        change_request=V43_CHANGE_REQUEST, request_class=data.request_class,
        baseline_version=42, candidate_version=43,
    )


def n2_input(n: int = 2000) -> VerifyInput:
    v1 = data.pricing_v1()
    return VerifyInput(
        handler=price_quote.handler, profile="pricing", baseline=v1,
        candidate=data.pricing_v2_unit_slip(v1), corpus=data.traffic(n),
        contract=Contract.load(CONTRACTS / "pricing.yaml"),
        request_class=data.request_class, baseline_version=1, candidate_version=2,
    )


VERIFY_SCENARIOS: dict[str, tuple[str, Callable[[], VerifyInput]]] = {
    "N1": ("silent approval: risk-features v42 -> v43", n1_input),
    "N2": ("pricing unit slip: mdr_rate 0.018 -> 1.8", n2_input),
}


def print_result(title: str, res: Any) -> None:
    print(f"\n== {title}: {res.verdict}")
    for r in res.reasons:
        if r["kind"] == "behaviour" and r.get("from") not in (None, "changed"):
            print(f"  [{r['effect']}] {r['field']} {r['from']} -> {r['to']}: {r['count']} of {r['of']} replayed. {r['why']}")
        elif r["kind"] == "behaviour":
            print(f"  [{r['effect']}] {r['field']}: {r['count']} of {r['of']} replayed. {r['why']}")
        elif r["kind"] == "contract":
            print(f"  [{r['effect']}] contract {r['id']} violated on {r['requests']} of {r['of']} recorded requests")
        else:
            print(f"  [{r['effect']}] {r}")


def run_scenario(name: str) -> dict[str, Any]:
    name = name.upper()
    if len(name) == 3 and name[0] == "I" and name[1:].isdigit():
        from demo.incident_catalogue import CATALOGUE, run_incident
        if name in CATALOGUE:
            return run_incident(name)
    if name in ("S4", "S5", "S9", "S11", "N25", "INCIDENT"):
        from demo.incident_scenarios import run_investigation_scenario
        return run_investigation_scenario(name)
    if name == "N20":
        from demo.mixed_versions import run_n20
        return run_n20()
    if name in ("N21", "N23"):
        from demo import decay_refs_scenarios
        return getattr(decay_refs_scenarios, f"run_{name.lower()}")()
    if name in ("N14", "N18", "N19"):
        from demo import state_scenarios
        return getattr(state_scenarios, f"run_{name.lower()}")()
    if name == "N22":
        from demo.policy_scenarios import run_n22
        return run_n22()
    if name == "N24":
        from demo.states_scenarios import run_n24
        return run_n24()
    if name == "N17":
        from demo.n17_sampling import run_n17
        return run_n17()
    if name == "GATE":
        from demo.gate_world import run_gate_demo
        return run_gate_demo()
    if name in ("S6", "N9"):
        from demo import scope_scenarios
        return getattr(scope_scenarios, f"run_{name.lower()}")()
    if name in ("N6", "N7"):
        from demo import graph_scenarios
        return getattr(graph_scenarios, f"run_{name.lower()}")()
    if name == "N13":
        from demo.n13_pricing import run_n13
        return run_n13()
    if name == "S10":
        from demo.fuzz_scenarios import run_s10
        return run_s10()
    from demo.outage_scenarios import SCENARIOS as OUTAGES
    if name in OUTAGES:
        return OUTAGES[name]()
    if name not in VERIFY_SCENARIOS:
        raise SystemExit(f"scenario {name} is not implemented locally yet; "
                         f"have: {', '.join([*VERIFY_SCENARIOS, 'S6', 'S10', 'N6', 'N7', 'N9', 'N13', 'N22', *OUTAGES, 'I01..I18'])}")
    title, make = VERIFY_SCENARIOS[name]
    inp = make()
    res = verify(inp)
    print_result(f"{name} {title} (SIMULATED traffic)", res)
    out: dict[str, Any] = {"verify": res.record}
    if res.blocking:
        from kasauti.repair.search import repair
        rep = repair(inp)
        out["repair"] = rep.to_json()
        rep.print()
    return out
