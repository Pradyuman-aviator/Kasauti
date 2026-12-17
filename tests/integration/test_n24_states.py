import json

from demo.scenarios_local import run_scenario
from demo.states_scenarios import APP, ENV, PROFILE, T0, _attest, control, gate_incident, stale_cache, world
from kasauti.attest.signer import LocalSigner
from kasauti.attest.verifier import load_public_key
from kasauti.reconcile.aws_reader import AwsStateReader, Target, run_reconcile, served_item
from kasauti.reconcile.memory import MemoryTable
from kasauti.reconcile.states import ServedRecord


def alert_kinds(r):
    return {m["kind"] for m in r["mismatches"] if m["severity"] == "alert"}


def test_n24_stale_cache_alerts_and_is_not_lpg_eligible():
    r = stale_cache()
    assert r["label"] == "SIMULATED"
    assert alert_kinds(r) == {"served_lags_deployed"}
    assert r["lpg_eligible"] is False and r["lpg"]["eligible"] is False
    assert r["states"] == {"desired": "43", "validated": ["42", "43"], "deployed": "43", "served": ["42"]}
    assert len(r["published"]) == 1 and "v42 on 700" in r["published"][0][1]


def test_n24_control_served_catches_up_and_is_lpg_eligible():
    r = control()
    assert r["mismatches"] == [] and r["lpg_eligible"] is True
    assert {c: s["share"] for c, s in r["lpg"]["shares"].items()} == {"UPI": 1.0, "CARD": 1.0}
    assert r["published"] == []


def test_n24_unattested_deployment_is_a_gate_incident():
    r = gate_incident()
    assert alert_kinds(r) == {"deployed_without_attestation"}
    assert r["states"]["deployed"] == "66" and r["lpg_eligible"] is False
    assert "GATE INCIDENT" in r["published"][0][1]


def test_n24_dispatch_and_recon_record():
    out = run_scenario("n24")
    assert set(out) == {"stale_cache", "control", "gate_incident", "label"}
    assert out["label"] == "SIMULATED"


def test_reconcile_run_writes_a_recon_item():
    now = T0 + 2100
    table, ac, signer = world(T0 + 1800, now)
    run_reconcile([Target(APP, ENV, PROFILE, cache_ttl_s=1800)], AwsStateReader(table, ac), now=now)
    recon = [it for (pk, _), it in table.items.items() if pk == f"RECON#{APP}#{ENV}#{PROFILE}"]
    assert len(recon) == 1 and recon[0]["lpg_eligible"] is True
    assert json.loads(recon[0]["record"])["alerts"] == 0


def test_reader_skips_revoked_forged_and_other_env_attestations():
    table, ac, signer = world(T0 + 1800, T0 + 2100)
    key = load_public_key(signer.public_key_der())
    assert AwsStateReader(table, ac, key).validated(APP, ENV, PROFILE) == {"42", "43"}
    # a forged attestation for v99, signed by another key
    _attest(table, LocalSigner(), 99, "2025-12-17T19:00:00Z")
    assert AwsStateReader(table, ac, key).validated(APP, ENV, PROFILE) == {"42", "43"}
    assert "99" in AwsStateReader(table, ac).validated(APP, ENV, PROFILE)  # no key configured: not checked
    # revoke v42's attestation
    table.put_item(Item={"pk": f"STATE#{APP}#{ENV}#{PROFILE}", "sk": "CURRENT", "revoked": ["att_v42"]})
    assert AwsStateReader(table, ac, key).validated(APP, ENV, PROFILE) == {"43"}
    # attestations for another environment never count here
    assert AwsStateReader(table, ac, key).validated(APP, "staging", PROFILE) == set()


def test_reader_desired_prefers_latest_request_and_served_respects_since():
    table = MemoryTable()
    reader = AwsStateReader(table, None)
    assert reader.desired(APP, ENV, PROFILE) is None
    for sk, v, at in (("int_a", "44", T0 - 50), ("int_b", "43", T0 - 10)):
        table.put_item(Item={"pk": f"DEPINTENT#{APP}#{ENV}#{PROFILE}", "sk": sk, "version": v, "requested_at": at})
    assert reader.desired(APP, ENV, PROFILE) == "43"
    for end in (T0, T0 + 300):
        table.put_item(Item=served_item(APP, ENV, ServedRecord("f", "1", PROFILE, 43, 5, end, "UPI")))
        table.put_item(Item=served_item(APP, ENV, ServedRecord("f", "1", PROFILE, 43, 7, end, "CARD")))
    got = reader.served(APP, ENV, PROFILE, since=T0 + 1)
    assert sorted((r.request_class, r.count, r.window_end) for r in got) == [("CARD", 7, T0 + 300), ("UPI", 5, T0 + 300)]


def test_reader_deployed_keeps_complete_deployments_of_this_profile():
    _, ac, _ = world(T0 + 1800, T0 + 2100)
    ac.complete(APP, ENV, "other-profile", 7, T0 + 50)
    ac.complete(APP, ENV, PROFILE, 44, T0 + 60, state="ROLLED_BACK")
    deps = AwsStateReader(MemoryTable(), ac).deployed(APP, ENV, PROFILE)
    assert [(d.version, d.completed_at, d.number) for d in sorted(deps, key=lambda d: d.number)] == [
        ("42", T0 - 86_400, 1), ("43", T0, 2)]
