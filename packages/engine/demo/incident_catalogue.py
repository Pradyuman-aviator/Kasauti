"""Incident catalogue I01-I18: public config-change postmortems at toy scale. SIMULATED.

Each entry is a small service modelled on one publicly documented incident in
which a configuration, data, policy or flag change (not a code deploy) caused
an outage. The run builds a VerifyInput (baseline and harmful config, recorded
style traffic, a contract written as the team could plausibly have written it
before the incident) and runs the real engine. Nothing here sets a verdict:
``expected`` is ground truth, checked by tests/integration/test_incident_catalogue.py.

I16-I18 are limitations: incidents Kasauti does not catch, with the reason.
They are kept so the catalogue does not only show wins.

`python -m kasauti.cli demo I05` runs one entry. docs/incidents.md is the table.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from demo.chillar_pay.incidents import (
    i01_fastly,
    i02_google_quota,
    i03_cloudflare_bgp_terms,
    i04_cloudflare_resolver_topology,
    i05_azure_ad_keys,
    i06_s3_capacity,
    i07_kinesis_threads,
    i08_azure_storage_flag,
    i09_reddit_labels,
    i10_exchange_y2k22,
    i11_r2_abuse_block,
    i12_cloudflare_killswitch,
    i13_gcp_maintenance_scope,
    i14_facebook_config_validator,
    i15_atlassian_cleanup,
    i16_facebook_backbone,
    i17_roblox_consul,
    i18_teams_cert,
)
from kasauti.compare.contract import Contract
from kasauti.verify.engine import Result, VerifyInput, verify
from kasauti.verify.versions import verify_code_versions

CONTRACTS = Path(__file__).parent / "chillar_pay" / "contracts"


@dataclass(frozen=True)
class Incident:
    id: str
    source: str            # company, date
    url: str
    change: str
    expected: str          # ground-truth verdict for the harmful change
    caught: str            # "yes" | "partly" | "no"
    module: ModuleType


def make_input(mod: ModuleType, candidate: dict[str, Any] | None = None, baseline: dict[str, Any] | None = None,
               n: int | None = None) -> VerifyInput:
    """Baseline v1 against the harmful v2 by default; any pair can be passed in."""
    base = baseline if baseline is not None else mod.config_v1()
    cand = candidate if candidate is not None else mod.config_v2(base)
    return VerifyInput(
        handler=mod.handler, profile=mod.PROFILE, baseline=base, candidate=cand,
        corpus=mod.traffic(n) if n is not None else mod.traffic(),
        contract=Contract.load(CONTRACTS / f"{mod.PROFILE}.yaml"),
        change_request=getattr(mod, "CHANGE_REQUEST", None),
        request_class=getattr(mod, "request_class", lambda r: "default"),
        baseline_version="before", candidate_version="after",
    )


def _print(title: str, res: Any) -> None:
    from demo.scenarios_local import print_result
    print_result(f"{title} (SIMULATED)", res)


def _out(inc: Incident, verdict: str, record: dict[str, Any], **extra: Any) -> dict[str, Any]:
    out = {"id": inc.id, "label": "SIMULATED", "source": inc.source, "url": inc.url, "verdict": verdict,
           "expected": inc.expected, "caught": inc.caught, "verify": record, **extra}
    print(f"   expected {inc.expected}, got {verdict}; caught: {inc.caught}. Source: {inc.url}")
    return out


def _single(inc: Incident) -> dict[str, Any]:
    res = verify(make_input(inc.module))
    _print(f"{inc.id} {inc.change} ({inc.source})", res)
    return _out(inc, res.verdict, res.record)


def _with_intended(inc: Incident) -> dict[str, Any]:
    """Also replay the change the operator meant to make: it should pass."""
    mod = inc.module
    intended: Result = verify(make_input(mod, candidate=mod.config_intended(mod.config_v1())))
    print(f"\n   intended change ({inc.id}): {intended.verdict}")
    res = verify(make_input(mod))
    _print(f"{inc.id} {inc.change} ({inc.source})", res)
    return _out(inc, res.verdict, res.record, intended_verdict=intended.verdict)


def _i04(inc: Incident) -> dict[str, Any]:
    mod = i04_cloudflare_resolver_topology
    v1 = mod.config_v1()
    v2 = mod.config_v2(v1)
    june = verify(make_input(mod, candidate=v2, baseline=v1))
    _print("I04 step 1, 6 June: DLS pre-prod service lists the resolver prefixes (dormant)", june)
    july = verify(make_input(mod, candidate=mod.config_v3(v2), baseline=v2))
    _print("I04 step 2, 14 July: offline test location attached; topology refresh", july)
    return _out(inc, july.verdict, july.record, steps={"2025-06-06": june.verdict, "2025-07-14": july.verdict})


def _i12(inc: Incident) -> dict[str, Any]:
    mod = i12_cloudflare_killswitch
    res = verify_code_versions(make_input(mod), mod.HANDLERS)
    print(f"\n== {inc.id} {inc.change} ({inc.source}) (SIMULATED): {res.verdict}")
    for code, r in res.by_version.items():
        print(f"  {code}: {r.verdict}")
        for reason in r.reasons:
            print(f"    [{reason['effect']}] {reason['kind']} {reason.get('signature') or reason.get('id')}: "
                  f"{reason.get('requests', reason.get('count'))} of {reason['of']} replayed")
    return _out(inc, res.verdict, res.record, code_versions=res.verdicts)


def _i18(inc: Incident) -> dict[str, Any]:
    mod = i18_teams_cert
    last = mod.check_at(mod.last_verification())
    near = mod.check_at(mod.hypothetical_change_near_expiry())
    print(f"\n== {inc.id} {inc.change} ({inc.source}) (SIMULATED)")
    print(f"   last change verified 30 days before expiry: {last['verdict']}")
    print("   expiry day: no change proposed, so no verification runs (a miss)")
    print(f"   had a change been verified 5 days before expiry: {near['verdict']}")
    return _out(inc, last["verdict"], last, near_expiry_verdict=near["verdict"])


CATALOGUE: dict[str, Incident] = {inc.id: inc for inc in [
    Incident("I01", "Fastly, 8 Jun 2021", "https://www.fastly.com/blog/summary-of-june-8-outage",
             "valid customer setting trips a latent bug in shared edge code", "BLOCKED", "yes", i01_fastly),
    Incident("I02", "Google Cloud, 14 Dec 2020", "https://status.cloud.google.com/incident/zall/20013",
             "quota automation cuts the User ID service's quota to 0", "BLOCKED", "yes", i02_google_quota),
    Incident("I03", "Cloudflare, 21 Jun 2022", "https://blog.cloudflare.com/cloudflare-outage-on-june-21-2022/",
             "reordered prefix-policy terms withdraw site-local prefixes", "BLOCKED", "yes",
             i03_cloudflare_bgp_terms),
    Incident("I04", "Cloudflare 1.1.1.1, 14 Jul 2025",
             "https://blog.cloudflare.com/cloudflare-1-1-1-1-incident-on-july-14-2025",
             "dormant topology entry, then a refresh withdraws the resolver prefixes", "BLOCKED", "partly",
             i04_cloudflare_resolver_topology),
    Incident("I05", "Microsoft Azure AD, 15 Mar 2021 (LN01-P8Z)", "https://azure.status.microsoft/en-us/status/history/",
             "key rotation removes a signing key still in use", "BLOCKED", "yes", i05_azure_ad_keys),
    Incident("I06", "Amazon S3, 28 Feb 2017", "https://aws.amazon.com/message/41926/",
             "capacity-removal input matches far more servers than intended", "BLOCKED", "yes", i06_s3_capacity),
    Incident("I07", "Amazon Kinesis, 25 Nov 2020", "https://aws.amazon.com/message/11201/",
             "capacity addition pushes every front-end past the OS thread limit", "BLOCKED", "yes",
             i07_kinesis_threads),
    Incident("I08", "Microsoft Azure Storage, 18 Nov 2014",
             "https://azure.microsoft.com/en-us/blog/final-root-cause-analysis-and-improvement-areas-nov-18-azure-storage-service-interruption/",
             "optimisation flag enabled for blob front-ends; infinite loop", "BLOCKED", "yes",
             i08_azure_storage_flag),
    Incident("I09", "Reddit, 14 Mar 2023",
             "https://www.reddit.com/r/RedditEng/comments/11xx5o0/you_broke_reddit_the_piday_outage/",
             "node label renamed; route-reflector selector matches nothing", "BLOCKED", "yes", i09_reddit_labels),
    Incident("I10", "Microsoft Exchange, 1 Jan 2022",
             "https://techcommunity.microsoft.com/blog/exchange/email-stuck-in-exchange-on-premises-transport-queues/3049447",
             "signature version 2201010001 overflows int32", "BLOCKED", "yes", i10_exchange_y2k22),
    Incident("I11", "Cloudflare R2, 6 Feb 2025", "https://blog.cloudflare.com/cloudflare-incident-on-february-6-2025/",
             "abuse block applied to the whole R2 gateway, not one bucket", "BLOCKED", "yes", i11_r2_abuse_block),
    Incident("I12", "Cloudflare, 5 Dec 2025", "https://blog.cloudflare.com/5-december-2025-outage/",
             "killswitch on an execute rule crashes the older proxy only", "BLOCKED", "yes",
             i12_cloudflare_killswitch),
    Incident("I13", "Google Cloud, 2 Jun 2019", "https://status.cloud.google.com/incident/cloud-networking/19009",
             "maintenance selector widens to several regions; control plane descheduled", "BLOCKED", "yes",
             i13_gcp_maintenance_scope),
    Incident("I14", "Facebook, 23 Sep 2010",
             "https://engineering.fb.com/2010/09/23/uncategorized/more-details-on-today-s-outage/",
             "new config value looks invalid; every request queries the DB to fix it", "BLOCKED", "partly",
             i14_facebook_config_validator),
    Incident("I15", "Atlassian, Apr 2022", "https://www.atlassian.com/engineering/post-incident-review-april-2022-outage",
             "app-removal list holds site IDs; whole sites deleted", "BLOCKED", "yes", i15_atlassian_cleanup),
    Incident("I16", "Facebook, 4 Oct 2021", "https://engineering.fb.com/2021/10/05/networking-traffic/outage-details/",
             "maintenance command disconnects the backbone; the audit tool was off: sent to a human, not blocked",
             "REVIEW_REQUIRED", "partly",
             i16_facebook_backbone),
    Incident("I17", "Roblox, 28-31 Oct 2021",
             "https://about.roblox.com/newsroom/2022/01/roblox-return-to-service-10-28-10-31-2021",
             "LIMITATION: Consul streaming enabled; contention only under load", "PASS", "no", i17_roblox_consul),
    Incident("I18", "Microsoft Teams, 3 Feb 2020", "https://www.theregister.com/2020/02/03/teams_down/",
             "LIMITATION: certificate expires with no change to gate", "PASS", "no", i18_teams_cert),
]}

_RUNNERS: dict[str, Callable[[Incident], dict[str, Any]]] = {
    "I04": _i04, "I06": _with_intended, "I11": _with_intended, "I12": _i12, "I15": _with_intended, "I18": _i18,
}


def run_incident(name: str) -> dict[str, Any]:
    inc = CATALOGUE[name.upper()]
    return _RUNNERS.get(inc.id, _single)(inc)


def run_all() -> dict[str, dict[str, Any]]:
    return {i: run_incident(i) for i in CATALOGUE}


def unchanged_input(mod: ModuleType) -> VerifyInput:
    """Control: candidate equals baseline (used by tests)."""
    inp = make_input(mod)
    return dataclasses.replace(inp, candidate=inp.baseline)
