from copy import deepcopy
from itertools import combinations, product

import pytest

from demo.scenarios_local import run_scenario
from kasauti.configaccess import get_config
from kasauti.generate.covering import ipog, measured_coverage
from kasauti.rollout.mixed import verify_mixed
from kasauti.sequences.store import Unsupported
from kasauti.verify.local_replay import snapshot


@pytest.mark.parametrize("t", [2, 3])
@pytest.mark.parametrize("constrained", [False, True])
def test_ipog_covers_valid_tuples(t, constrained):
    params = {"a": [0, 1], "b": [0, 1, 2], "c": [0, 1], "d": [0, 1], "e": [0, 1]}
    constraint = (lambda row: not (row["a"] == 1 and row["b"] == 2) and row["c"] != row["e"]) if constrained else None
    full = [dict(zip(params, values, strict=True)) for values in product(*params.values())]
    valid = [row for row in full if constraint is None or constraint(row)]
    rows = ipog(params, t, constraint)
    assert all(row in valid for row in rows)
    assert len(rows) < len(full)
    # Independent oracle, not the generator's own coverage calculation.
    for keys in combinations(params, t):
        assert {tuple(row[key] for key in keys) for row in rows} == {
            tuple(row[key] for key in keys) for row in valid}
    assert measured_coverage(rows, params, t, constraint) == 1
    assert rows == ipog(params, t, constraint)


def test_measured_rows_and_impossible_constraints():
    params = {"a": [None, 1], "b": [0, 1]}
    assert measured_coverage([{"a": None, "b": 0}], params, 2, None) == .25
    assert measured_coverage([{"a": None}, {"a": 9, "b": 0}], params, 2, None) == 0
    assert ipog(params, 2, lambda row: False) == []
    assert measured_coverage([], params, 2, lambda row: False) == 1
    with pytest.raises(ValueError):
        ipog(params, 4)
    with pytest.raises(ValueError):
        ipog({"empty": []})


def test_n20_controls_pass_and_mixed_fail():
    result = run_scenario("N20")
    assert result["verdict"] == "BLOCKED"
    runs = result["evidence"][0]["runs"]
    assert len(runs) == 4
    assert [r["status"] for r in runs] == ["PASS", "PASS", "BLOCKED", "BLOCKED"]
    assert all(r["why"] == "unsafe during rollout; each version is consistent alone" for r in result["reasons"])
    assert result["evidence"][0]["coverage"] == 1
    assert runs[0]["responses"][0]["body"]["quoted_fee"] == "0.18"
    assert runs[1]["responses"][0]["body"]["quoted_fee"] == "0.19"


@pytest.mark.parametrize("length", [1, 4, 5, 8])
def test_assignments_config_reads_and_input_isolation(length):
    def handler(request, context):
        cfg = get_config("p")
        value = cfg["value"]
        cfg["value"] = "mutated"
        request["mutated"] = True
        return {"body": {"value": value}}

    sequence = [("h", {}) for _ in range(length)]
    baseline, candidate = snapshot("p", {"value": "old"}, "old"), snapshot("p", {"value": "new"}, "new")
    before = deepcopy((sequence, baseline, candidate))
    result = verify_mixed([sequence], {"h": handler}, baseline, candidate, {"ok": lambda responses: True})
    assert result["verdict"] == "PASS"
    assert (sequence, baseline, candidate) == before
    runs = result["evidence"][0]["runs"]
    if length <= 4:
        assert len(runs) == 2 ** length
    else:
        assert len(runs) < 2 ** length
    for run in runs:
        for assignment, response, reads in zip(run["assignment"], run["responses"], run["reads"], strict=True):
            expected = "old" if assignment == "baseline" else "new"
            assert response["body"]["value"] == expected
            assert reads[0]["version"] == expected
    assert result["evidence"][0]["coverage"] == 1


def test_control_failure_is_not_called_mixed_only():
    result = verify_mixed([[("h", {}), ("h", {})]], {"h": lambda r, c: {"body": {}}},
                          {}, {}, {"broken": lambda responses: False})
    assert result["verdict"] == "BLOCKED"
    assert all("each version is consistent alone" not in reason["why"] for reason in result["reasons"])


def test_uncertainty_and_crashes():
    def unsupported(request, context):
        raise Unsupported("unsupported I/O")

    def crash(request, context):
        raise KeyError("broken")

    def bad_invariant(responses):
        raise ValueError("invalid expectation")

    for handler, invariants, expected in [
        (unsupported, {"ok": lambda r: True}, "INCONCLUSIVE"),
        (crash, {"ok": lambda r: True}, "BLOCKED"),
        (lambda r, c: {}, {"invalid": bad_invariant}, "INCONCLUSIVE"),
    ]:
        result = verify_mixed([[("h", {})]], {"h": handler}, {}, {}, invariants)
        assert result["verdict"] == expected
    assert verify_mixed([], {}, {}, {}, {})["verdict"] == "INCONCLUSIVE"
    assert verify_mixed([[]], {}, {}, {}, {})["verdict"] == "INCONCLUSIVE"
