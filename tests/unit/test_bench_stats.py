from unittest.mock import Mock

from bench import harness
from bench.harness import b1_schema, clopper_pearson, upper_one_sided
from demo.chillar_pay import data


def test_clopper_pearson_known_values():
    lo, hi = clopper_pearson(0, 200)
    assert lo == 0 and abs(hi - 0.0183) < 0.001
    assert abs(upper_one_sided(0, 200) - 0.0149) < 0.001     # "0/200 -> <= 1.5%" from the design doc


def test_schema_baseline_blocks_unit_slip_not_v42():
    v42 = data.risk_features_v42()
    assert not b1_schema(v42)
    v42["categories"]["5411"]["decline_threshold"] *= 100
    assert b1_schema(v42)


def test_comparison_reuses_baseline_observations(monkeypatch):
    record = Mock(wraps=harness.run_one)
    monkeypatch.setattr(harness, "run_one", record)
    compare = harness._compare_candidates(data.traffic(3))
    compare(data.risk_features_v42())
    compare(data.risk_features_v43())
    assert record.call_count == 3


def test_suite_runs_all_ten_seeds_on_the_subset(monkeypatch):
    run = Mock(side_effect=lambda **args: dict(args))
    monkeypatch.setattr(harness, "run", run)
    results = harness.run_suite(70)
    assert results["n_bad"] == results["n_benign"] == 70
    assert results["seed_subset"] == [
        {"n_bad": 7, "n_benign": 7, "seed": seed} for seed in range(10)
    ]
