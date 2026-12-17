"""Run demo scenarios locally (no AWS). `python -m kasauti.cli demo N1`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from demo.chillar_pay import data
from demo.chillar_pay.change_requests import V43_CHANGE_REQUEST
from demo.chillar_pay.score_payment import handler
from kasauti.compare.contract import Contract
from kasauti.verify.engine import VerifyInput, verify

CONTRACTS = Path(__file__).parent / "chillar_pay" / "contracts"


def n1_input(n: int = 2000) -> VerifyInput:
    v42 = data.risk_features_v42()
    return VerifyInput(
        handler=handler, profile="risk-features", baseline=v42, candidate=data.risk_features_v43(v42),
        corpus=data.traffic(n), contract=Contract.load(CONTRACTS / "risk-features.yaml"),
        change_request=V43_CHANGE_REQUEST, request_class=data.request_class,
        baseline_version=42, candidate_version=43,
    )


def print_result(title: str, res: Any) -> None:
    print(f"\n== {title}: {res.verdict}")
    for r in res.reasons:
        if r["kind"] == "behaviour":
            print(f"  [{r['effect']}] {r['field']} {r['from']} -> {r['to']}: {r['count']} of {r['of']} replayed. {r['why']}")
        elif r["kind"] == "contract":
            print(f"  [{r['effect']}] contract {r['id']} violated on {r['requests']} of {r['of']} recorded requests")
        else:
            print(f"  [{r['effect']}] {r}")
    for nt in res.notes:
        print(f"  [note] {nt.get('field')} {nt.get('from')} -> {nt.get('to')}: {nt.get('count')}. {nt.get('why')}")


def run_scenario(name: str) -> dict[str, Any]:
    name = name.upper()
    if name != "N1":
        raise SystemExit(f"scenario {name} is not implemented locally yet")
    inp = n1_input()
    res = verify(inp)
    print_result("N1 verify risk-features v42 -> v43 (SIMULATED traffic)", res)
    out: dict[str, Any] = {"verify": res.record}
    try:
        from kasauti.repair.search import repair
    except ImportError:
        return out
    if res.blocking:
        rep = repair(inp)
        out["repair"] = rep.to_json()
        rep.print()
    return out
