import pytest

from demo import n17_sampling
from demo.n17_sampling import run
from kasauti.blast.estimate import weighted_rate


def test_naive_fraction_overstates_and_weighted_is_closer():
    runs = [run(seed=s, production=6000) for s in range(3)]
    for r in runs:
        assert r["naive_fraction"] > 3 * r["true_rate"]
    naive_err = sum(abs(r["naive_fraction"] - r["true_rate"]) for r in runs)
    weighted_err = sum(abs(r["weighted"]["estimate"] - r["true_rate"]) for r in runs)
    assert weighted_err < naive_err / 3


def test_rule_of_three_when_nothing_changed():
    est = weighted_rate([(False, 0.1, "a")] * 300)
    assert est.estimate == 0 and abs(est.high - 0.01) < 1e-9 and "rule of three" in est.method


def test_known_population_uses_horvitz_thompson_and_reports_zero_stratum():
    rows = [(True, 0.25, "changed"), (False, 0.5, "unchanged")]
    estimate = weighted_rate(rows, resamples=1, population_size=10)
    assert estimate.estimate == estimate.low == estimate.high == 0.4
    assert estimate.label == "ESTIMATED"
    assert "Horvitz" in estimate.method
    assert estimate.zero_stratum_upper == {"unchanged": 1.0}
    assert weighted_rate(rows, resamples=1).estimate == pytest.approx(2 / 3)


@pytest.mark.parametrize("probability", [0, -1, 1.1, float("nan")])
def test_invalid_probabilities_are_rejected_even_for_zero_observations(probability):
    with pytest.raises(ValueError, match="inclusion probability"):
        weighted_rate([(False, probability, "invalid")])


def test_n17_reports_signed_bias_and_interval_coverage(monkeypatch):
    runs = [
        {"true_rate": 0.02, "naive_fraction": 0.10, "weighted": weighted_rate([], population_size=20).to_json(),
         "covered": True},
        {"true_rate": 0.01, "naive_fraction": 0.04, "weighted": {"estimate": 0.011}, "covered": False},
    ]
    monkeypatch.setattr(n17_sampling, "run", lambda seed: runs[seed])
    result = n17_sampling.run_n17(seeds=2)
    assert result["naive_bias"] == pytest.approx(0.055)
    assert result["weighted_bias"] == pytest.approx(-0.0095)
    assert result["interval_coverage"] == 0.5
