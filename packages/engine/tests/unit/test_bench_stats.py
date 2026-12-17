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


def test_suite_runs_the_main_table_on_ten_seeds(monkeypatch):
    def fake_run(**args):
        gates = {name: {"recall": 1.0, "caught": 1, "false_blocks": 0} for name in harness.GATE_NAMES}
        return {**args, "harmful": 1, "harmless": 1, "gates": gates}

    run = Mock(side_effect=fake_run)
    monkeypatch.setattr(harness, "run", run)
    monkeypatch.setattr(harness, "Oracle", Mock(return_value=Mock(evaluations=0)))
    results = harness.run_suite(70, components=False)
    assert results["n_bad"] == results["n_benign"] == 70
    assert [call.kwargs["seed"] for call in run.call_args_list] == list(range(10))
    assert [call.kwargs.get("ablations", False) for call in run.call_args_list] == [True] + [False] * 9
    assert all(call.kwargs["n_bad"] == 70 for call in run.call_args_list)
    assert results["seeds"]["B6 Kasauti"]["pooled_caught"] == 10
