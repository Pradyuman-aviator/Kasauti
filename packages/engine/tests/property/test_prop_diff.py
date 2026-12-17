"""Properties of change units (kasauti/diff/units.py).

4. Round trip: apply_units(a, diff(a, b)) == b, and diff(a, a) == [] for arbitrary nested JSON.
   Also: units are disjoint (unique paths, unique ids) and applying any subset never touches
   a path outside that subset, which is what corrective repair relies on.
"""

from __future__ import annotations

import copy
import json

from hypothesis import example, given, settings
from hypothesis import strategies as st
from prop_support import JSON, examples, json_objects

from kasauti.diff.units import apply_units, diff


def same(a, b) -> bool:
    """JSON equality that tells true from 1 (Python's == does not)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
        return False
    return a == b


@settings(max_examples=examples(300))
@given(JSON, JSON)
@example({"a": 1}, {"a": True})
@example({"a": [0]}, {"a": [False]})
@example({"a": {"b": 1}}, {"a": 5})
@example({"a": 5}, {"a": {"b": 1}})
@example({"": {"": 1}}, {"": {}})
@example([1, 2], {"x": 1})
def test_apply_diff_round_trips(a, b):
    a0, b0 = copy.deepcopy(a), copy.deepcopy(b)
    units = diff(a, b)
    out = apply_units(a, units)
    assert same(out, b)
    assert same(a, a0) and same(b, b0)          # neither input is mutated


@settings(max_examples=examples(300))
@given(JSON)
def test_diff_of_equal_values_is_empty(a):
    assert diff(a, a) == []
    assert diff(a, copy.deepcopy(a)) == []
    assert diff(a, json.loads(json.dumps(a))) == []


@settings(max_examples=examples(200))
@given(json_objects(), json_objects())
@example({"a.b": 1, "a": {"b": 1}}, {"a.b": 2, "a": {"b": 2}})
@example({"a": {"b.c": 1, "b": {"c": 1}}}, {"a": {"b.c": 2, "b": {"c": 2}}})
def test_units_are_disjoint_and_ids_unique(a, b):
    units = diff(a, b)
    paths = [u.path for u in units]
    assert len(set(paths)) == len(paths)
    # no unit is nested inside another: they can be reverted independently
    for p in paths:
        assert not any(q != p and q[: len(p)] == p for q in paths)
    ids = [u.id for u in units]
    assert len(set(ids)) == len(ids), ids


@settings(max_examples=examples(200))
@given(json_objects(), json_objects(), st.data())
def test_applying_a_subset_changes_only_that_subset(a, b, data):
    units = diff(a, b)
    keep = data.draw(st.lists(st.sampled_from(units), unique_by=lambda u: u.path) if units else st.just([]))
    out = apply_units(a, keep)
    # the kept units now match b; the reverted ones still match a
    assert diff(out, apply_units(out, [])) == []
    left = {u.path for u in diff(out, b)}
    assert left == {u.path for u in units} - {u.path for u in keep}
