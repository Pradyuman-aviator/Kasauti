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
