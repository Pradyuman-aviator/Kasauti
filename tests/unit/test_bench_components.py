"""#31: component baselines C4-C6 and their report section."""

from bench import components, harness


def test_c4_blind_retry_duplicates_and_reconciliation_does_not():
    r = components.c4_reconciliation()
    arms = list(r["duplicates"])
    c4, kasauti = arms
    assert r["duplicates"] == {c4: 1, kasauti: 0}
    after = r["cases"]["timeout after AppConfig accepted"]
    assert after[c4]["deployments_of_v43"] == 2 and after[kasauti]["deployments_of_v43"] == 1
    assert r["cases"]["another deployment lands, then timeout"][kasauti]["final_state"] == "SUPERSEDED"


def test_c5_metric_at_baseline_wrongly_verifies_and_minimum_observation_does_not():
    r = components.c5_recovery(seeds=10)
    assert r["n25"] == {"v03": "VERIFIED", "kasauti": "RECOVERY_UNVERIFIED", "message": "40 seen, 300 needed"}
    assert r["not_recovered"]["v03_wrongly_verified"] > 0
    assert r["not_recovered"]["kasauti_wrongly_verified"] == 0
    low = [row for row in r["rows"] if row["requests"] < 300]
    assert all(row["kasauti_verified"] == 0 for row in low)          # not enough traffic: never VERIFIED


def test_c6_never_blocking_on_generated_lets_n14_through():
    r = components.c6_generated()
    n14 = next(row for row in r["rows"] if row["change"].startswith("N14"))
    assert n14["recorded_verdict"] == "PASS" and not n14["c6_blocks"] and n14["kasauti_blocks"]
    assert r["kasauti_harmful_passed"] == 0 < r["c6_harmful_passed"]
    assert r["kasauti_benign_blocked"] == r["c6_benign_blocked"]     # generated evidence adds no false block


def test_report_includes_c4_to_c6():
    comps = {"C4": components.c4_reconciliation(), "C5": components.c5_recovery(seeds=2),
             "C6": components.c6_generated()}
    text = "\n".join(harness.component_report_c4_c6(comps))
    for heading in ("**C4", "**C5", "**C6"):
        assert heading in text
    assert "not covered" not in text
