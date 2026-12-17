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
