from demo.chillar_pay import admin_authorizer as aa
from demo.state_scenarios import n14


def test_recorded_passes_but_generated_counterexample_blocks():
    r = n14()
    assert r["recorded_verdict"] == "PASS" and r["verdict"] == "BLOCKED"
    b = r["blocking"][0]
    assert b["id"] == "admin-only-for-allowlisted-roles"
    assert all(b["conditions"].values())
    assert b["counterexample"]["role"] == "contractor" and "region" in b["counterexample"]


def test_control_precondition_violating_request_does_not_block():
    cand = aa.policy_v1()
    cand["roles"]["root"] = {"regions": ["*"], "admin": True}     # root is not in the HR directory
    r = n14(policy_candidate=cand)
    assert r["verdict"] != "BLOCKED" and r["discarded_invalid"] > 0
