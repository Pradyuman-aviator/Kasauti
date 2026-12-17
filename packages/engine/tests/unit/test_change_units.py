import pytest

from kasauti.diff.units import apply_units, diff


@pytest.mark.parametrize(("old", "new"), [(False, 0), (True, 1), (0, False), (1.0, True)])
def test_boolean_and_number_are_distinct(old, new):
    baseline = {"setting": old}
    candidate = {"setting": new}

    units = diff(baseline, candidate)

    assert [unit.id for unit in units] == ["setting"]
    assert type(apply_units(baseline, units)["setting"]) is type(new)


def test_nested_list_changes_are_one_unit():
    baseline = {"values": [1, {"enabled": True}]}
    candidate = {"values": [1.0, {"enabled": 1}]}

    units = diff(baseline, candidate)

    assert [unit.id for unit in units] == ["values"]
    output = apply_units(baseline, units)
    assert type(output["values"][1]["enabled"]) is int
    output["values"][1]["enabled"] = False
    assert candidate["values"][1]["enabled"] == 1


def test_equivalent_json_numbers_and_object_key_order_are_unchanged():
    assert diff([{"a": 1, "b": [2.0]}], [{"b": [2], "a": 1.0}]) == []


@pytest.mark.parametrize(
    ("old", "new"),
    [({"tier": "basic"}, [1]), ([1], [1, 2]), ([1], {"tier": "basic"}), (None, "new"), (True, None)],
)
def test_root_replacement_round_trips(old, new):
    units = diff(old, new)

    assert [(unit.path, unit.kind) for unit in units] == [((), "change")]
    assert apply_units(old, units) == new
    assert apply_units(old, []) == old


def test_null_and_missing_are_distinct_and_subtrees_stay_atomic():
    baseline = {"keep": {"tier": "basic"}, "obsolete": None}
    candidate = {"keep": {"tier": "basic"}, "new": {"required": None}}

    units = diff(baseline, candidate)

    assert [(unit.id, unit.kind) for unit in units] == [("new", "add"), ("obsolete", "remove")]
    assert apply_units(baseline, units[:1]) == {**baseline, "new": {"required": None}}
    assert apply_units(baseline, units) == candidate
