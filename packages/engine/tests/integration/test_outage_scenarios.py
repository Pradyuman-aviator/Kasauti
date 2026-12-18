"""Ground truth for the outage reproductions (issue #34). All SIMULATED; verdicts come from the real engine."""

import dataclasses

import pytest

from demo import outage_scenarios as outage
from demo.chillar_pay.outages import bot_features, order_router, quota_service, sensor_content, waf_rules
from kasauti.compare.contract import Contract
from kasauti.repair.search import repair
from kasauti.verify.engine import verify
from kasauti.verify.versions import verify_code_versions


def _ids(res):
    return {r.get("id") for r in res.reasons if r["kind"] == "contract"}


def _crashes(res):
    return {r["signature"] for r in res.reasons if r["kind"] == "crash"}


def _no_change(inp):
    return dataclasses.replace(inp, candidate=inp.baseline)


# S1 Cloudflare 18 Nov 2025
def test_s1_generator_without_filter_doubles_features_past_limit():
    inp = outage.s1_input()
    names = [f["name"] for f in inp.candidate["features"]]
    assert len(names) == 214 > bot_features.FEATURE_LIMIT and len(set(names)) == 107


def test_s1_consumer_crash_blocks():
    res = verify(outage.s1_input())
    assert res.verdict == "BLOCKED"
    assert _crashes(res) == {"FeatureLimitExceeded: load_features"}


def test_s1_unchanged_file_passes():
    assert verify(_no_change(outage.s1_input())).verdict == "PASS"


# S2 CrowdStrike 19 Jul 2024
def test_s2_out_of_bounds_template_blocks():
    res = verify(outage.s2_input())
    assert res.verdict == "BLOCKED"
    assert _crashes(res) == {"IndexError: <genexpr>"}
    assert all(r["requests"] == 80 for r in res.reasons)            # only named-pipe events


def test_s2_repair_isolates_the_one_template():
    rep = repair(outage.s2_input())
    assert rep.conflicts == [[f"templates.{sensor_content.BAD_TEMPLATE}"]]
    assert [(o.revert, o.kept, o.of, o.verdict) for o in rep.options] == [
        ([f"templates.{sensor_content.BAD_TEMPLATE}"], 11, 12, "PASS")]


# S3 Google Cloud 12 Jun 2025
def test_s3_blank_row_crashes_only_new_code():
    res = verify_code_versions(outage.s3_input(), quota_service.HANDLERS)
    assert res.verdicts == {"v1": "PASS", "v2": "BLOCKED"}
    assert res.verdict == "BLOCKED"
    assert {r["code_version"] for r in res.reasons} == {"v2"}
    assert _crashes(res.by_version["v2"]) == {"TypeError: handler_v2"}


def test_s3_single_version_replay_misses_it():
    assert verify(outage.s3_input()).verdict == "PASS"                  # v1 only


# S7 AWS 20 Oct 2025
def test_s7_empty_record_set_blocked_by_invariant():
    res = verify(outage.s7_input())
    assert res.verdict == "BLOCKED"
    assert "dns-record-set-never-empty" in _ids(res)


# S8 UniSuper May 2024
def test_s8_blank_term_blocked():
    res = verify(outage.s8_input())
    assert res.verdict == "BLOCKED"
    assert "no-defaulted-term" in _ids(res)
    assert any(r["kind"] == "behaviour" and r["from"] == "KEEP" and r["to"] == "DELETE" for r in res.reasons)


def test_s8_node_change_alone_goes_to_a_human():
    # The cleanup service never reads node counts, so replay cannot vouch for the change.
    inp = outage.s8_input()
    cand = dataclasses.replace(inp, candidate={**inp.baseline, "deployments": {
        **inp.baseline["deployments"], "super-prod": {"term": "perpetual", "nodes": 16}}})
    res = verify(cand)
    assert res.verdict == "REVIEW_REQUIRED"
    assert [r["id"] for r in res.reasons] == ["unexercised-change"]


# N3 auth flip
def test_n3_wildcard_admin_blocked_by_security_invariant():
    res = verify(outage.n3_input())
    assert res.verdict == "BLOCKED"
    assert "admin-only-for-allowlisted-roles" in _ids(res)


# N4 write intent
def test_n4_replies_identical_but_write_intent_changes():
    inp = outage.n4_input(n=20)
    from demo.chillar_pay.outages.ledger_writer import post_entry
    for req in inp.corpus:
        old, new = post_entry(req, inp.baseline), post_entry(req, inp.candidate)
        assert (old["status"], old["entry_id"]) == (new["status"], new["entry_id"])
    res = verify(inp)
    assert res.verdict == "BLOCKED"
    assert "ledger-writes-are-conditional" in _ids(res)
    assert any(r["kind"] == "behaviour" and r["field"] == "$.write_intents" for r in res.reasons)


# N5 side-effect amplification
def test_n5_duplicate_provider_blocked_when_critical():
    res = verify(outage.n5_input())
    assert res.verdict == "BLOCKED"
    assert [r["field"] for r in res.reasons] == ["$.outbound_calls"]


def test_n5_review_required_when_contract_marks_calls_non_critical():
    raw = Contract.load(outage.CONTRACTS / "notify.yaml").raw
    raw = {**raw, "fields": {**raw["fields"], "$.outbound_calls": {"comparator": "count", "critical": False}}}
    assert verify(outage.n5_input(contract=Contract.from_dict(raw))).verdict == "REVIEW_REQUIRED"


# N10 Cloudflare 2 Jul 2019
def test_n10_matcher_is_bounded_and_deterministic():
    assert waf_rules.match(".*=.*", "a=b") == waf_rules.match(".*=.*", "a=b")
    assert waf_rules.match(".*=.*", "a=b")[0] is True
    matched, steps = waf_rules.match(".*.*.*.*=.*;x", "a" * 200, budget=1000)
    assert not matched and steps == 1000


def test_n10_backtracking_rule_blocked_by_performance_comparator():
    res = verify(outage.n10_input())
    assert res.verdict == "BLOCKED"
    assert [r["field"] for r in res.reasons] == ["$.cost.regex_steps"]   # actions unchanged: cost only


# N11 Knight Capital 1 Aug 2012
def test_n11_flag_safe_on_new_build_blocked_on_old():
    res = verify_code_versions(outage.n11_input(), order_router.HANDLERS)
    assert res.verdicts == {"v1 (1 of 8 hosts)": "BLOCKED", "v2": "PASS"}
    assert res.verdict == "BLOCKED"
    assert "never-send-more-than-ordered" in _ids(res.by_version["v1 (1 of 8 hosts)"])


# dispatch
@pytest.mark.parametrize("name", sorted(outage.SCENARIOS))
def test_every_outage_scenario_runs_through_run_scenario(name, capsys):
    from demo.scenarios_local import run_scenario
    out = run_scenario(name)
    assert out["verify"]["verdict"] == "BLOCKED"
    assert "SIMULATED" in capsys.readouterr().out
