"""Ground truth for S10, N6, N7, N9 and N13 (§14.1). SIMULATED inputs, MEASURED verdicts."""

from demo import graph_scenarios as gs
from demo.fuzz_scenarios import run_s10
from demo.n13_pricing import INTERACTING, run_n13
from demo.scenarios_local import run_scenario
from demo.scope_scenarios import N9_INITIAL_SELECTED, N9_NEWLY_SELECTED, run_n9


def test_n6_incompatible_combination_blocked_and_remembered():
    out = run_scenario("N6")
    steps = out["steps"]
    assert [s["verdict"] for s in steps] == ["PASS", "BLOCKED", "PASS", "PASS", "BLOCKED"]
    assert steps[1]["missing"] == [gs.N6_REMOVED] and not steps[1]["known"]
    assert steps[1]["facts"][0]["consumer_version"] == "12" and steps[1]["facts"][0]["provider_version"] == "43"
    rollback = steps[4]
    assert rollback["known"] and rollback["evidence"] == ["run_n6_v43"]   # blocked at once, evidence linked
    assert out["remembered"] == 1


def test_n7_unsafe_order_refused_safe_order_reported():
    out = gs.run_n7()
    assert out["requested"]["verdict"] == "REFUSED" and out["requested"]["failed_step"] == 1
    assert out["requested"]["snapshot"] == {gs.MP: "13", gs.RF: "42"}
    assert out["plan"] == {"verdict": "PASS", "order": [gs.RF, gs.MP]}
    safe = [o for o, v in out["ground_truth"].items() if v == "PASS"]
    assert safe == [" -> ".join(out["plan"]["order"])]                    # the only safe order, by brute force
    strict = out["strict_variant"]
    assert strict["verdict"] == "BLOCKED" and set(strict["ground_truth"].values()) == {"REFUSED"}


def test_n9_stale_inventory_refused_by_stage2_and_reverify_shows_new_effect():
    out = run_n9()
    assert out["first"]["verdict"] == "PASS" and out["first"]["effect"] == N9_INITIAL_SELECTED
    assert out["stage2_unchanged"] == "ALLOWED"
    assert out["stage2_stale"].startswith("REFUSED (check 6)")
    assert out["reverify"]["verdict"] == "BLOCKED"
    assert out["reverify"]["effect"] == N9_INITIAL_SELECTED + N9_NEWLY_SELECTED


def test_n13_either_edit_two_repairs_keep_59_of_60_and_no_over_removal():
    out = run_n13(n=600)
    assert out["verify"]["verdict"] == "BLOCKED"
    assert any(r["kind"] == "contract" and r["id"] == "fee-at-most-3-percent" for r in out["verify"]["reasons"])
    opts = out["repair"]["options"]
    assert sorted(o["revert"][0] for o in opts) == sorted(INTERACTING)
    assert all(len(o["revert"]) == 1 and o["kept"] == 59 and o["of"] == 60 and o["verdict"] == "PASS" for o in opts)
    truth = out["ground_truth"]
    assert truth["units"] == 60 and truth["min_corrective_size"] == 1
    assert truth["single_unit_repairs"] == sorted(INTERACTING)
    assert out["c1_whole_set"]["kept"] == 58 and out["c1_whole_set"]["over_removal"] == 1


def test_s10_gate_fuzz_catches_every_harmful_and_blocks_no_benign():
    out = run_s10(n_bad=14, n_benign=10, corpus_n=100, oracle_n=600)
    b6 = out["summary"]["gates"]["B6 Kasauti"]
    assert out["summary"]["harmful"] > 0
    assert b6["caught"] == out["summary"]["harmful"]
    assert out["b6_benign_blocked"] == 0
