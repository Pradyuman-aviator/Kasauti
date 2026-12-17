"""Runtime scope guard as deployed: signed grants, per-call decisions, DynamoDB budget (#23)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from demo import scope_scenarios as sc
from demo.chillar_pay import nightly_cleanup
from kasauti.attest.signer import LocalSigner, sign_statement
from kasauti.attest.verifier import Refused, load_public_key
from kasauti.scope.effect import measure
from kasauti.scopeguard.attestation import load_grant, plan_version, scope_statement
from kasauti.scopeguard.aws import JOB, GuardDeps, decide
from kasauti.scopeguard.guard import MemoryBudgetStore

IDS = ["md00003", "md00010", "md00042", "md00077", "md00100"]
SIGNER = LocalSigner()
KEY = load_public_key(SIGNER.public_key_der())


def grant_for(plan, run_id="scope_a", authz=None, now=None, signer=SIGNER):
    authz = authz or sc.AUTHZ
    result = measure(nightly_cleanup.run, plan, sc.inventory(), sc.CASCADES, authz, sc.HARD_LIMITS,
                     author="role/cleanup-agent")
    st = scope_statement(job=JOB, plan=plan, result=result, authorization=authz, author="role/cleanup-agent",
                         run_id=run_id, now=now)
    return sign_statement(st, signer).to_json()


def deps(envelopes, revoked=(), budget=None, changed=()):
    acted = []

    def act(action, target):
        if target in changed:
            return False
        acted.append((action, target))
        return True
    d = GuardDeps(envelopes.get, lambda: set(revoked), KEY, budget or MemoryBudgetStore(), act)
    return d, acted


def ask(d, target, run_id="scope_a", plan=None, action="cancel_mandate"):
    return decide({"run_id": run_id, "plan_version": plan_version(plan or sc.plan(IDS)), "action": action,
                   "target_id": target}, d)


def test_only_a_pass_is_signed():
    with pytest.raises(ValueError):
        grant_for(sc.plan([]))  # the Cloudflare-shaped empty plan is BLOCKED: nothing to sign


def test_grant_round_trip():
    g = load_grant(grant_for(sc.plan(IDS)), KEY, job=JOB, run_id="scope_a", revoked=set())
    assert g.target_set == frozenset(IDS) and g.plan_version == plan_version(sc.plan(IDS))
    assert g.authorization["max_targets_abs"] == 5 and g.authorization["expires_at"] > 0


def test_tampered_or_foreign_grants_are_refused():
    env = grant_for(sc.plan(IDS))
    with pytest.raises(Refused):
        load_grant(env, load_public_key(LocalSigner().public_key_der()), job=JOB, run_id="scope_a", revoked=set())
    with pytest.raises(Refused, match="another run"):
        load_grant(env, KEY, job=JOB, run_id="scope_b", revoked=set())
    with pytest.raises(Refused, match="revoked"):
        load_grant(env, KEY, job=JOB, run_id="scope_a", revoked={"att_scope_a"})
    forged = dict(env, payload=env["payload"][:-8] + "AAAAAAA=")
    with pytest.raises(Refused):
        load_grant(forged, KEY, job=JOB, run_id="scope_a", revoked=set())


def test_guard_executes_the_attested_targets_and_nothing_else():
    d, acted = deps({"scope_a": grant_for(sc.plan(IDS))})
    assert all(ask(d, t)["allowed"] for t in IDS)
    assert ask(d, "md00999")["reason"] == "target not in the attested target set"
    assert [t for _, t in acted] == IDS


def test_buggy_plan_reaching_the_job_cancels_nothing():
    d, acted = deps({"scope_a": grant_for(sc.plan(IDS))})
    out = [ask(d, f"md{i:05d}", plan=sc.plan([])) for i in range(1100)]   # empty plan: every SELECTED mandate
    assert not any(o["allowed"] for o in out) and acted == []
    assert {o["reason"] for o in out} == {"config version is not the attested one"}


def test_missing_revoked_expired_or_malformed_requests_fail_closed():
    env = grant_for(sc.plan(IDS))
    assert ask(deps({})[0], IDS[0])["reason"] == "no scope grant for this run"
    assert ask(deps({"scope_a": env}, revoked={"scope_a"})[0], IDS[0])["allowed"] is False
    old = grant_for(sc.plan(IDS), now=datetime.now(timezone.utc) - timedelta(days=2))
    assert ask(deps({"scope_a": old})[0], IDS[0])["reason"] == "authorization expired"
    assert ask(deps({"scope_a": env})[0], IDS[0], action="drop_table")["reason"] == "malformed guard request"
    assert ask(deps({"scope_a": {"payload": 5}})[0], IDS[0])["allowed"] is False


def test_changed_target_is_skipped_and_budget_is_shared_across_runs():
    budget = MemoryBudgetStore()
    authz = dict(sc.AUTHZ, max_targets_abs=5)
    first, second = IDS[:3], ["md00200", "md00201", "md00202"]
    envs = {"scope_a": grant_for(sc.plan(first), authz=authz), "scope_b": grant_for(sc.plan(second), "scope_b", authz)}
    d, _ = deps(envs, budget=budget, changed={"md00042"})
    assert [ask(d, t, plan=sc.plan(first))["reason"] for t in first] == [
        "ok", "ok", "target changed since verification (condition failed); skipped"]
    # the slot of a skipped target stays used: 3 of 5 gone, so the second run gets 2 of its 3
    reasons = [ask(d, t, "scope_b", plan=sc.plan(second))["reason"] for t in second]
    assert reasons == ["ok", "ok", "authorization budget exhausted"]
    assert ask(d, IDS[0], plan=sc.plan(first))["reason"] == "retry of a counted target"


def test_dynamo_budget_transaction_outcomes():
    pytest.importorskip("botocore")
    import botocore.session
    from botocore.stub import Stubber

    from kasauti.scopeguard.aws import DynamoBudgetStore

    ddb = botocore.session.get_session().create_client("dynamodb", region_name="ap-south-1",
                                                       aws_access_key_id="x", aws_secret_access_key="x")
    store = DynamoBudgetStore(ddb, "t")
    with Stubber(ddb) as stub:
        stub.add_response("transact_write_items", {})
        for codes in (["ConditionalCheckFailed", "None"], ["None", "ConditionalCheckFailed"]):
            stub.add_client_error("transact_write_items", "TransactionCanceledException", "cancelled", 400,
                                  response_meta={}, modeled_fields={"CancellationReasons": [{"Code": c} for c in codes]})
        assert store.add_target_if_absent("AZ", "md1", 5) == "added"
        assert store.add_target_if_absent("AZ", "md1", 5) == "already"
        assert store.add_target_if_absent("AZ", "md2", 5) == "over_budget"
