"""Ground truth for the incident catalogue I01-I18. All SIMULATED; verdicts come from the real engine."""

import dataclasses

import pytest

from demo import incident_catalogue as cat
from demo.chillar_pay.incidents import i04_cloudflare_resolver_topology as i04
from demo.chillar_pay.incidents import i06_s3_capacity as i06
from demo.chillar_pay.incidents import i11_r2_abuse_block as i11
from demo.chillar_pay.incidents import i12_cloudflare_killswitch as i12
from demo.chillar_pay.incidents import i14_facebook_config_validator as i14
from demo.chillar_pay.incidents import i15_atlassian_cleanup as i15
from demo.chillar_pay.incidents import i18_teams_cert as i18
from demo.scenarios_local import run_scenario
from kasauti.compare.contract import Contract
from kasauti.verify.engine import verify
from kasauti.verify.versions import verify_code_versions

REPLAYED = [k for k in cat.CATALOGUE if k != "I18"]


def _ids(res):
    return {r.get("id") for r in res.reasons if r["kind"] == "contract"}


def _crashes(res):
    return {r["signature"] for r in res.reasons if r["kind"] == "crash"}


def _fields(res):
    return {r.get("field") for r in res.reasons if r["kind"] == "behaviour"}


def test_catalogue_has_at_least_15_catches_and_2_limitations():
    caught = [i for i in cat.CATALOGUE.values() if i.caught in ("yes", "partly")]
    missed = [i for i in cat.CATALOGUE.values() if i.caught == "no"]
    assert len(caught) >= 15 and len(missed) >= 2
    assert all(i.expected == "PASS" for i in missed)
    assert len({i.source for i in cat.CATALOGUE.values()}) == len(cat.CATALOGUE)     # one incident each


@pytest.mark.parametrize("name", list(cat.CATALOGUE))
def test_demo_command_matches_ground_truth(name):
    out = run_scenario(name)
    assert out["label"] == "SIMULATED"
    assert out["verdict"] == cat.CATALOGUE[name].expected


@pytest.mark.parametrize("name", [k for k in REPLAYED if k != "I12"])
def test_unchanged_config_passes(name):
    assert verify(cat.unchanged_input(cat.CATALOGUE[name].module)).verdict == "PASS"


def test_contracts_load_and_name_their_profile():
    for name in REPLAYED:
        mod = cat.CATALOGUE[name].module
        assert Contract.load(cat.CONTRACTS / f"{mod.PROFILE}.yaml").profile == mod.PROFILE


# Specific reasons, so a verdict cannot be right for the wrong reason.
def test_i01_latent_bug_crashes_every_service():
    res = verify(cat.make_input(cat.CATALOGUE["I01"].module))
    assert _crashes(res) == {"IndexError: _compile"}
    assert res.reasons[0]["requests"] == res.n            # not only video.example: the bundle is shared


def test_i02_auth_result_flips_for_writes_only():
    res = verify(cat.make_input(cat.CATALOGUE["I02"].module))
    [r] = res.reasons
    assert (r["field"], r["from"], r["to"]) == ("$.result", "OK", "REJECTED") and r["count"] < res.n


def test_i03_reorder_withdraws_site_local_only():
    res = verify(cat.make_input(cat.CATALOGUE["I03"].module))
    assert "site-local-prefixes-always-advertised" in _ids(res)
    assert all(req["prefix_class"] == "site-local" for req in cat.make_input(cat.CATALOGUE["I03"].module).corpus
               if f"{req['id']}" in res.failing_ids)


def test_i04_dormant_change_passes_and_refresh_blocks():
    v1 = i04.config_v1()
    v2 = i04.config_v2(v1)
    assert verify(cat.make_input(i04, candidate=v2, baseline=v1)).verdict == "PASS"     # the honest miss
    july = verify(cat.make_input(i04, candidate=i04.config_v3(v2), baseline=v2))
    assert july.verdict == "BLOCKED" and _fields(july) == {"$.advertised"}
    # The 14 July change alone (without the 6 June entry) would have been harmless.
    alone = i04.config_v1()
    alone["services"]["dls-preprod"]["locations"] = ["TEST-OFFLINE"]
    assert verify(cat.make_input(i04, candidate=alone, baseline=v1)).verdict == "PASS"


def test_i05_tokens_signed_with_retained_key_stop_validating():
    inp = cat.make_input(cat.CATALOGUE["I05"].module)
    res = verify(inp)
    old_key = sum(1 for r in inp.corpus if r["kid"] == "k-2020-11")
    assert res.reasons[0]["count"] == old_key > 0


def test_i06_intended_removal_passes_mistyped_blocks():
    assert verify(cat.make_input(i06, candidate=i06.config_intended())).verdict == "PASS"
    assert "subsystem-keeps-minimum-capacity" in _ids(verify(cat.make_input(i06)))


def test_i07_thread_limit_crash():
    assert _crashes(verify(cat.make_input(cat.CATALOGUE["I07"].module))) == {"ThreadLimitExceeded: build_shard_map"}


def test_i08_only_blob_requests_time_out():
    inp = cat.make_input(cat.CATALOGUE["I08"].module)
    res = verify(inp)
    assert _crashes(res) == {"RequestTimeout: _cached_lookup"}
    assert res.reasons[0]["requests"] == sum(1 for r in inp.corpus if r["kind"] == "blob")


def test_i09_label_rename_empties_route_reflectors():
    res = verify(cat.make_input(cat.CATALOGUE["I09"].module))
    assert "at-least-one-route-reflector" in _ids(res) and "$.reachable" in _fields(res)


def test_i10_int32_overflow():
    assert _crashes(verify(cat.make_input(cat.CATALOGUE["I10"].module))) == {"OverflowError: _as_int32"}


def test_i11_scoped_block_within_bound_gateway_block_over_it():
    assert verify(cat.make_input(i11, candidate=i11.config_intended())).verdict == "PASS"
    res = verify(cat.make_input(i11))
    [r] = res.reasons
    assert r["field"] == "$.served" and "permits at most 2%" in r["why"]


def test_i12_older_proxy_only():
    res = verify_code_versions(cat.make_input(i12), i12.HANDLERS)
    assert res.verdicts == {"FL1 (older proxy)": "BLOCKED", "FL2": "PASS"}
    assert verify(cat.make_input(i12)).verdict == "PASS"            # FL2-only replay misses it


def test_i13_control_plane_descheduled():
    assert "control-plane-survives-maintenance" in _ids(verify(cat.make_input(cat.CATALOGUE["I13"].module)))


def test_i14_caught_only_through_the_cost_field():
    inp = cat.make_input(i14)
    assert _fields(verify(inp)) == {"$.cost.db_queries"}
    raw = dict(inp.contract.raw)
    raw["fields"] = {k: v for k, v in raw["fields"].items() if k != "$.cost.db_queries"}
    without_cost = Contract.from_dict(raw)
    res = verify(dataclasses.replace(inp, contract=without_cost))
    # replay alone no longer sees it; the static type check (int -> str) still blocks it
    assert _fields(res) == set()
    assert [(r["id"], r["path"]) for r in res.reasons] == [("type-changed", "feed_cache_ttl_s")]
    assert res.verdict == "BLOCKED"


def test_i15_invariant_does_the_work():
    assert verify(cat.make_input(i15, candidate=i15.config_intended())).verdict == "PASS"
    res = verify(cat.make_input(i15))
    assert _ids(res) == {"cleanup-never-removes-a-site"}
    assert not any(r["kind"] == "behaviour" for r in res.reasons)    # the field change was authorized


def test_i16_unread_audit_switch_goes_to_a_human_i17_still_missed():
    # Both replay identically. I16 also switches off capacity_assessment, a setting no replayed
    # request reads: replay cannot vouch for it, so a human must. I17 changes nothing replay can't see.
    res16 = verify(cat.make_input(cat.CATALOGUE["I16"].module))
    assert res16.verdict == "REVIEW_REQUIRED" and res16.changed_ids == []
    assert [(r["id"], r["paths"]) for r in res16.reasons] == [("unexercised-change", ["capacity_assessment.enabled"])]
    res17 = verify(cat.make_input(cat.CATALOGUE["I17"].module))
    assert res17.verdict == "PASS" and res17.changed_ids == []


def test_i18_expiry_outside_horizon_passes_inside_blocks():
    assert i18.check_at(i18.last_verification())["verdict"] == "PASS"
    assert i18.check_at(i18.hypothetical_change_near_expiry())["verdict"] == "BLOCKED"
