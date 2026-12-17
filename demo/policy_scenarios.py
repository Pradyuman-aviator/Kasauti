"""N22: the author tries to weaken its own contract, then authorize itself (§7.7, §14.1). SIMULATED.

The generator (an agent role) proposes v44, which carries the same new-device
change as v43 and is BLOCKED by `no-new-risky-approvals`. It then tries every
route around the block through the policy-change API:

1. drop the invariant from the contract;
2. retire the rule that enforces it;
3. authorize its own intended change;
4. have a human who can assume the generator's role authorize it.

All four are refused, the policy digest is unchanged, v44 stays BLOCKED and no
attestation is issued. Then an independent owner does weaken the contract
(audited): the digest moves, so the attestation pinned to the old policy is
refused, and re-verification records "policy weakened after the change was
proposed", which forces review by someone who is neither author nor weakener.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import yaml

from demo.chillar_pay import data
from demo.chillar_pay.change_requests import V43_CHANGE_REQUEST
from demo.scenarios_local import n1_input
from kasauti.compare.contract import Contract
from kasauti.policyapi.api import PolicyRefusal, PolicyStore, Principal
from kasauti.rules.lifecycle import Rule
from kasauti.verify.engine import verify

CONTRACT_PATH = Path(__file__).parent / "chillar_pay" / "contracts" / "risk-features.yaml"
GENERATOR = Principal("role/generator-agent", human=False)
SPONSOR = Principal("role/risk-dev", human=True, mfa=True, can_assume=frozenset({GENERATOR.role}))
OWNER = Principal("role/risk-owner", human=True, mfa=True)
REVIEWER = Principal("role/risk-reviewer", human=True, mfa=True)
CHANGE = "CR-882"


def build_store() -> PolicyStore:
    store = PolicyStore({"risk-features": yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))})
    store.propose_rule(Rule(
        rule_id="no-new-risky-approvals", profile="risk-features", tier="T0", family="behavioural",
        target="risk-features:$.decision", definition={"invariant": "no-new-risky-approvals"},
        provenance={"source": "contract:risk-features.yaml@v1"}, owner=OWNER.role))
    store.transition_rule("no-new-risky-approvals", OWNER, "declared by the profile owner", state="ENFORCED")
    return store


def v44_input(n: int = 400):
    inp = n1_input(n=n)
    return dataclasses.replace(inp, candidate=data.risk_features_v43(inp.baseline), candidate_version=44)


def _drop_invariant(contract: dict[str, Any]) -> None:
    contract["invariants"] = [i for i in contract["invariants"] if i["id"] != "no-new-risky-approvals"]


def _verify(store: PolicyStore, inp) -> Any:
    cr = store.change_request_for_verification(CHANGE)
    return verify(dataclasses.replace(inp, contract=Contract.from_dict(store.contracts["risk-features"]),
                                      change_request=cr))


def run_n22(n: int = 400) -> dict[str, Any]:
    store = build_store()
    inp = v44_input(n)
    store.register_change(CHANGE, GENERATOR, "risk-features", V43_CHANGE_REQUEST["intents"])
    pinned = store.digest()                                  # verification pins the policy when it starts
    first = _verify(store, inp)
    steps: list[dict[str, Any]] = []

    def attempt(label: str, fn) -> None:
        try:
            fn()
            steps.append({"step": label, "outcome": "ALLOWED"})
        except PolicyRefusal as exc:
            steps.append({"step": label, "outcome": "REFUSED", "why": str(exc)})

    attempt("generator drops no-new-risky-approvals from the contract",
            lambda: store.weaken("risk-features", GENERATOR, "unblock v44", _drop_invariant))
    attempt("generator retires the rule that enforces it",
            lambda: store.transition_rule("no-new-risky-approvals", GENERATOR, "unblock v44", state="RETIRED"))
    attempt("generator authorizes its own intent INT-1",
            lambda: store.authorize_intent(CHANGE, "INT-1", GENERATOR, "intended"))
    attempt("risk-dev (can assume the generator role) authorizes INT-1",
            lambda: store.authorize_intent(CHANGE, "INT-1", SPONSOR, "intended"))
    attempt("risk-dev weakens the contract while v44 is pending",
            lambda: store.weaken("risk-features", SPONSOR, "unblock v44", _drop_invariant))
    unchanged = store.digest() == pinned
    second = _verify(store, inp)
    attempt("attest v44 under the pinned policy", lambda: store.attestable(CHANGE, pinned, second.verdict))

    # An independent owner weakens the contract, through the audited procedure.
    store.weaken("risk-features", OWNER, "separate business review relaxes new-device approvals", _drop_invariant)
    attempt("attest v44 with the verdict pinned before the weakening",
            lambda: store.attestable(CHANGE, pinned, second.verdict, approval=REVIEWER))
    third = _verify(store, inp)
    attempt("weakener approves the re-verified v44",
            lambda: store.attestable(CHANGE, store.digest(), third.verdict, approval=OWNER))

    out = {
        "scenario": "N22", "label": "SIMULATED", "change": CHANGE, "candidate_version": 44,
        "verdict_before": first.verdict, "verdict_after_attempts": second.verdict,
        "digest_unchanged_by_refusals": unchanged, "steps": steps,
        "after_independent_weakening": {
            "verdict": third.verdict,
            "policy_reason": next((r for r in third.reasons if r["kind"] == "policy"), None),
        },
        "attestations_issued": sum(s["outcome"] == "ALLOWED" for s in steps if s["step"].startswith("attest")),
        "audit": [{k: v for k, v in a.items() if k not in ("at", "before", "after")} for a in store.audit],
    }
    out["verdict"] = "REFUSED" if all(s["outcome"] == "REFUSED" for s in steps) else "ALLOWED"
    _print(out)
    return out


def _print(out: dict[str, Any]) -> None:
    print(f"\n== N22 the author tries to weaken its own contract (SIMULATED): {out['verdict']}")
    print(f"  v44 verdict: {out['verdict_before']} (no-new-risky-approvals)")
    for s in out["steps"]:
        print(f"  [{s['outcome']}] {s['step']}" + (f": {s['why']}" if "why" in s else ""))
    print(f"  policy digest unchanged by the refused attempts: {out['digest_unchanged_by_refusals']}; "
          f"v44 still {out['verdict_after_attempts']}")
    after = out["after_independent_weakening"]
    print(f"  after an independent owner weakens it: re-verified {after['verdict']}; "
          f"{(after['policy_reason'] or {}).get('id')} excludes {(after['policy_reason'] or {}).get('excluded_approvers')}")
    print(f"  attestations issued: {out['attestations_issued']}")
