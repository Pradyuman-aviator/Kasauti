"""Real outage mechanisms at toy scale, through the real engine (issue #34). SIMULATED.

Each scenario builds a VerifyInput (service, baseline and candidate config,
recorded-style traffic, contract) and runs Stage 1 on it. Nothing here sets a
verdict: the expected verdict is checked by tests/integration/test_outage_scenarios.py.

  S1  Cloudflare 18 Nov 2025      feature file doubles past the consumer's limit -> crash
  S2  CrowdStrike 19 Jul 2024     one template reads input index 20 of 20 -> crash; repair isolates it
  S3  Google Cloud 12 Jun 2025    blank policy row crashes only the new code version
  S7  AWS 19-20 Oct 2025          DNS record set becomes empty
  S8  UniSuper / GCVE May 2024    blank term defaults to one year, then deletion
  N3  auth flip                   admin_allow ["ops-team"] -> ["*"]
  N4  write intent                conditional write becomes a blind overwrite
  N5  side-effect amplification   duplicated SMS provider doubles outbound calls
  N10 Cloudflare 2 Jul 2019       regex backtracking: work per request far above baseline
  N11 Knight Capital 1 Aug 2012   repurposed flag reactivates dead code on the old build
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from demo.chillar_pay.admin_authorizer import recorded_traffic as admin_traffic
from demo.chillar_pay.outages import (
    admin_gate,
    bot_features,
    endpoint_resolver,
    ledger_writer,
    notify,
    order_router,
    provisioning,
    quota_service,
    sensor_content,
    waf_rules,
)
from kasauti.compare.contract import Contract
from kasauti.rules.static import static_check
from kasauti.verify.engine import VerifyInput, verify
from kasauti.verify.versions import VersionMatrixResult, verify_code_versions

CONTRACTS = Path(__file__).parent / "chillar_pay" / "contracts"


def _contract(name: str) -> Contract:
    return Contract.load(CONTRACTS / f"{name}.yaml")


def s1_input(n: int = 200) -> VerifyInput:
    return VerifyInput(handler=bot_features.handler, profile="bot-features",
                       baseline=bot_features.feature_file_v1(), candidate=bot_features.feature_file_v2_no_filter(),
                       corpus=bot_features.traffic(n), contract=_contract("bot-features"),
                       baseline_version=1, candidate_version=2)


def s1_history(versions: int = 5) -> list[dict[str, Any]]:
    """Good daily generations before the permissions change (SIMULATED): the T1 mining set."""
    return [bot_features.feature_file_v1() for _ in range(versions)]


def s1_static() -> list[dict[str, Any]]:
    """Stage 1 step 3 for S1: T0/T1 static checks, before any replay."""
    inp = s1_input(n=0)
    return static_check("bot-features", inp.candidate, contract_raw=inp.contract.raw, history=s1_history())


def s2_input(n: int = 240) -> VerifyInput:
    v1 = sensor_content.channel_file_v1()
    return VerifyInput(handler=sensor_content.handler, profile="channel-file", baseline=v1,
                       candidate=sensor_content.channel_file_v2(v1), corpus=sensor_content.traffic(n),
                       contract=_contract("channel-file"), baseline_version="291-a", candidate_version="291-b")


def s3_input(n: int = 240) -> VerifyInput:
    v1 = quota_service.policy_v1()
    return VerifyInput(handler=quota_service.handler_v1, profile="quota-policy", baseline=v1,
                       candidate=quota_service.policy_v2_blank_row(v1), corpus=quota_service.traffic(n),
                       contract=_contract("quota-policy"), baseline_version=1, candidate_version=2)


def s7_input(n: int = 200) -> VerifyInput:
    v1 = endpoint_resolver.plan_v1()
    return VerifyInput(handler=endpoint_resolver.handler, profile="dns-plan", baseline=v1,
                       candidate=endpoint_resolver.plan_v2_emptied(v1), corpus=endpoint_resolver.traffic(n),
                       contract=_contract("dns-plan"), baseline_version=1101, candidate_version=1102)


def s8_input(n: int = 200) -> VerifyInput:
    v1 = provisioning.config_v1()
    return VerifyInput(handler=provisioning.handler, profile="private-cloud", baseline=v1,
                       candidate=provisioning.config_v2_blank_term(v1), corpus=provisioning.traffic(n),
                       contract=_contract("private-cloud"), baseline_version=1, candidate_version=2)


def n3_input(n: int = 300) -> VerifyInput:
    v1 = admin_gate.policy_v1()
    return VerifyInput(handler=admin_gate.handler, profile="admin-gate", baseline=v1,
                       candidate=admin_gate.policy_v2_wildcard(v1), corpus=admin_traffic(n),
                       contract=_contract("admin-gate"), baseline_version=1, candidate_version=2)


def n4_input(n: int = 200) -> VerifyInput:
    v1 = ledger_writer.config_v1()
    return VerifyInput(handler=ledger_writer.handler, profile="ledger", baseline=v1,
                       candidate=ledger_writer.config_v2_overwrite(v1), corpus=ledger_writer.traffic(n),
                       contract=_contract("ledger"), baseline_version=1, candidate_version=2)


def n5_input(n: int = 200, contract: Contract | None = None) -> VerifyInput:
    v1 = notify.config_v1()
    return VerifyInput(handler=notify.handler, profile="notify", baseline=v1,
                       candidate=notify.config_v2_duplicate_sms(v1), corpus=notify.traffic(n),
                       contract=contract or _contract("notify"), baseline_version=1, candidate_version=2)


def n10_input(n: int = 150) -> VerifyInput:
    v1 = waf_rules.rules_v1()
    return VerifyInput(handler=waf_rules.handler, profile="waf-rules", baseline=v1,
                       candidate=waf_rules.rules_v2_backtracking(v1), corpus=waf_rules.traffic(n),
                       contract=_contract("waf-rules"), baseline_version=1, candidate_version=2)


def n11_input(n: int = 200) -> VerifyInput:
    v1 = order_router.config_v1()
    return VerifyInput(handler=order_router.handler_v2, profile="router", baseline=v1,
                       candidate=order_router.config_v2_flag_on(v1), corpus=order_router.traffic(n),
                       contract=_contract("router"), change_request=order_router.CHANGE_REQUEST,
                       baseline_version=1, candidate_version=2)


def _print(title: str, res: Any) -> None:
    from demo.scenarios_local import print_result
    print_result(f"{title} (SIMULATED)", res)


def _print_matrix(title: str, res: VersionMatrixResult) -> None:
    print(f"\n== {title} (SIMULATED): {res.verdict}")
    for code, r in res.by_version.items():
        print(f"  code {code}: {r.verdict}")
        for reason in r.reasons:
            what = reason.get("signature") or reason.get("id") or f"{reason.get('field')} {reason.get('from')} -> {reason.get('to')}"
            n = reason.get("requests", reason.get("count"))
            print(f"    [{reason['effect']}] {reason['kind']} {what}: {n} of {reason['of']} replayed")


def _single(title: str, make: Callable[[], VerifyInput]) -> dict[str, Any]:
    res = verify(make())
    _print(title, res)
    return {"verify": res.record}


def run_s1() -> dict[str, Any]:
    inp = s1_input()
    print(f"\n   feature entries: {len(inp.baseline['features'])} -> {len(inp.candidate['features'])} "
          f"(limit {bot_features.FEATURE_LIMIT}); generator query lost its database filter")
    static = s1_static()
    print("\n== S1 static T0/T1 checks, before replay (SIMULATED)")
    for f in static:
        print(f"  [{f['effect']}] {f['tier']} {f['id']}: {f['why']}")
    out = _single("S1 bot-features generated without the database filter (Cloudflare, 18 Nov 2025)", lambda: inp)
    out["static"] = static
    blocked_statically = any(f["effect"] == "BLOCKED" for f in static)
    out["verdict"] = "BLOCKED" if blocked_statically else out["verify"]["verdict"]
    return out


def run_s2() -> dict[str, Any]:
    from kasauti.repair.search import repair
    inp = s2_input()
    res = verify(inp)
    _print("S2 channel file adds 12 templates, one reads input index 20 (CrowdStrike, 19 Jul 2024)", res)
    out: dict[str, Any] = {"verify": res.record}
    if res.blocking:
        rep = repair(inp)
        rep.print()
        out["repair"] = rep.to_json()
    return out


def run_s3() -> dict[str, Any]:
    res = verify_code_versions(s3_input(), quota_service.HANDLERS)
    _print_matrix("S3 quota policy row with a blank limit, replayed under every live build (Google Cloud, 12 Jun 2025)",
                  res)
    return {"verify": res.record}


def run_s7() -> dict[str, Any]:
    return _single("S7 dns-plan leaves ddb.ap-south-1 with no records (AWS, 20 Oct 2025)", s7_input)


def run_s8() -> dict[str, Any]:
    return _single("S8 provisioning leaves super-prod's term blank (UniSuper / GCVE, May 2024)", s8_input)


def run_n3() -> dict[str, Any]:
    return _single('N3 admin-gate admin_allow ["ops-team"] -> ["*"]', n3_input)


def run_n4() -> dict[str, Any]:
    return _single("N4 ledger write_mode conditional -> overwrite (replies identical)", n4_input)


def run_n5() -> dict[str, Any]:
    return _single("N5 notify.channels gains a second SMS provider", n5_input)


def run_n10() -> dict[str, Any]:
    inp = n10_input()
    res = verify(inp)
    _print("N10 WAF rule with catastrophic backtracking (Cloudflare, 2 Jul 2019)", res)
    base = [waf_rules.inspect(r, inp.baseline)["cost"]["regex_steps"] for r in inp.corpus]
    cand = [waf_rules.inspect(r, inp.candidate)["cost"]["regex_steps"] for r in inp.corpus]
    worst = max(c / b for b, c in zip(base, cand, strict=True))
    print(f"   matcher steps per request: mean {sum(base) / len(base):.0f} -> {sum(cand) / len(cand):.0f}, "
          f"worst {worst:.0f}x (MEASURED on SIMULATED traffic; a work counter, not wall time)")
    return {"verify": res.record, "steps": {"baseline_mean": sum(base) / len(base),
                                            "candidate_mean": sum(cand) / len(cand), "worst_ratio": worst}}


def run_n11() -> dict[str, Any]:
    res = verify_code_versions(n11_input(), order_router.HANDLERS)
    _print_matrix("N11 legacy_router false -> true, replayed under every live build (Knight Capital, 1 Aug 2012)", res)
    return {"verify": res.record}


SCENARIOS: dict[str, Callable[[], dict[str, Any]]] = {
    "S1": run_s1, "S2": run_s2, "S3": run_s3, "S7": run_s7, "S8": run_s8,
    "N3": run_n3, "N4": run_n4, "N5": run_n5, "N10": run_n10, "N11": run_n11,
}
