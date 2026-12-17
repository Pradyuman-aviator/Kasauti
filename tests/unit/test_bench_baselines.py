import copy

import pytest

from bench import harness
from bench.b2_unit_tests import b2_unit_tests, failures
from bench.baselines import Oracle, make_b3, rollout
from bench.components import wilson
from demo.chillar_pay import data


@pytest.fixture(scope="module")
def v42():
    return data.risk_features_v42()


@pytest.fixture(scope="module")
def oracle():
    return Oracle(data.traffic(600, seed=777))


def _without_5411(cfg):
    cfg = copy.deepcopy(cfg)
    del cfg["categories"]["5411"]
    return cfg


def test_b2_passes_v42_and_blocks_obvious_bad_cases(v42):
    assert failures(v42) == []
    empty = copy.deepcopy(v42)
    empty["device_rules"]["new_device"]["fallback"] = ""
    inverted = copy.deepcopy(v42)
    inverted["categories"]["5411"]["step_up_threshold"] = 0.9
    inverted["categories"]["5411"]["decline_threshold"] = 0.8
    assert failures(empty) == ["check_fallback_is_known"]
    assert "check_every_merchant_category_present" in failures(_without_5411(v42))
    assert "check_step_up_below_decline" in failures(inverted)
    # v43 is valid by the spec: velocity 0 and fallback "inherit" are both allowed values
    assert not b2_unit_tests(data.risk_features_v43(v42))


def test_b3_mined_invariants_pass_v42_and_block_bad_cases(v42):
    gate = make_b3(v42)
    assert gate.rules and not gate(v42)
    assert gate(data.risk_features_v43(v42))            # "inherit" never seen in the history
    assert gate(_without_5411(v42))
    slip = copy.deepcopy(v42)
    slip["categories"]["5411"]["decline_threshold"] *= 100
    assert gate(slip)
    stricter = copy.deepcopy(v42)
    stricter["device_rules"]["new_device"]["velocity_limit_per_hour"] = 5
    assert not gate(stricter)


def test_oracle_matches_the_engine_based_oracle(v42):
    traffic = data.traffic(300, seed=777)
    fast = Oracle(traffic)
    for cfg in (v42, data.risk_features_v43(v42), _without_5411(v42)):
        assert fast.harmful(cfg) == harness.oracle(cfg, traffic)
    fast.flags(v42)
    assert fast.evaluations == 3                          # repeated configs come from the cache


def test_b5_lets_http_200_wrong_decisions_through(oracle, v42):
    flags = oracle.flags(data.risk_features_v43(v42))
    silent = rollout(flags)
    assert not silent["alarm_fired"] and silent["crashes_served"] == 0
    assert silent["wrong_served"] == rollout(flags, alarm=False)["wrong_served"] > 0
    loud = rollout(oracle.flags(_without_5411(v42)))
    assert loud["alarm_fired"] and loud["crashes_served"] > 0


def test_rollout_alarm_stops_after_the_first_bad_minute():
    all_crash = rollout([(True, False)] * 1000)
    assert all_crash["stopped_after_minute"] == 0 and 0 < all_crash["crashes_served"] < 100
    quiet = rollout([(False, True)] * 1000)
    assert not quiet["alarm_fired"] and quiet["wrong_served"] == rollout([(False, True)] * 1000, alarm=False)["wrong_served"]
    assert 0 < quiet["wrong_served"] < 1000               # the ramp keeps early traffic on the baseline


def test_quick_run_reports_all_baselines_and_ablations(oracle):
    r = harness.run(n_bad=7, n_benign=7, corpus_n=100, oracle_n=600, ablations=True, oracle=oracle)
    assert tuple(r["gates"]) == harness.GATE_NAMES
    assert tuple(r["ablations"]) == harness.ABLATION_NAMES
    assert r["ablations"]["B6 full"]["caught"] == r["gates"]["B6 Kasauti"]["caught"]
    assert set(r["noise_ablation"]) == {"with noise control", "minus noise control"}
    assert r["gates"]["B5 alarm rollback"]["wrong_served"] > 0
    assert r["gates"]["B0 no gate"]["wrong_served"] >= r["gates"]["B5 alarm rollback"]["wrong_served"]
    text = harness.report(r)
    for heading in ("## Main table", "## B5 alarm-based rollback", "## Ablations", "## Caveats", "Gap found"):
        assert heading in text


def test_wilson_interval_known_value():
    lo, hi = wilson(5, 100)
    assert abs(lo - 0.0215) < 0.001 and abs(hi - 0.1118) < 0.001
