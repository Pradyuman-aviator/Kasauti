"""Properties of field comparators (kasauti/compare/contract.py: FieldRule.compare).

6. Monotonic compare is antisymmetric with respect to 'stricter'; numeric values within the
   tolerance are 'same'. Plus the basics every comparator must respect: reflexivity, MISSING
   handling, and 'ignore' never reporting a change.
"""

from __future__ import annotations

import math

from hypothesis import assume, example, given, settings
from hypothesis import strategies as st
from prop_support import JSON, examples

from kasauti.compare.contract import MISSING, FieldRule

ORDERS = st.lists(st.text(min_size=1, max_size=5), min_size=1, max_size=6, unique=True)
NUM = st.floats(-1e12, 1e12, allow_nan=False) | st.integers(-(10**12), 10**12)
COMPARATORS = ["exact", "numeric", "set", "pattern", "budget", "count", "monotonic", "ignore"]


@settings(max_examples=examples(300))
@given(ORDERS, st.data())
def test_monotonic_is_antisymmetric(order, data):
    rule = FieldRule("$.d", comparator="monotonic", order=order)
    a = data.draw(st.sampled_from(order) | st.text(max_size=3))
    b = data.draw(st.sampled_from(order) | st.text(max_size=3))
    ab, ba = rule.compare(a, b), rule.compare(b, a)
    assert not (ab == "stricter" and ba == "stricter")
    if ab == "stricter":
        assert ba == "changed"
    if a == b:
        assert ab == ba == "same"
    elif a in order and b in order:
        assert {ab, ba} == {"stricter", "changed"}      # exactly one direction is stricter
        assert (ab == "stricter") == (order.index(b) > order.index(a))
    else:
        assert ab == ba == "changed"                     # an unknown value is never "stricter"


@settings(max_examples=examples(300))
@given(ORDERS, st.data())
def test_monotonic_stricter_is_transitive(order, data):
    rule = FieldRule("$.d", comparator="monotonic", order=order)
    a, b, c = (data.draw(st.sampled_from(order)) for _ in range(3))
    if rule.compare(a, b) == "stricter" and rule.compare(b, c) == "stricter":
        assert rule.compare(a, c) == "stricter"


@settings(max_examples=examples(400))
@given(NUM, NUM, st.floats(0, 1e6, allow_nan=False), st.floats(0, 1, allow_nan=False))
@example(0.1, 0.30000000000000004, 0.2, 0.0)
@example(1e12, -1e12, 0.0, 1.0)
def test_numeric_within_tolerance_is_same(a, b, abs_tol, rel_tol):
    rule = FieldRule("$.x", comparator="numeric", abs_tol=abs_tol, rel_tol=rel_tol)
    tol = max(abs_tol, rel_tol * abs(a))
    res = rule.compare(a, b)
    assert res in ("same", "changed")
    if abs(a - b) <= tol:
        assert res == "same", (a, b, tol)
    # the boundary itself: widening the tolerance to the exact gap always makes it "same"
    gap = abs(a - b)
    assert FieldRule("$.x", comparator="numeric", abs_tol=gap).compare(a, b) == "same"


@settings(max_examples=examples(300))
@given(NUM, NUM, st.floats(0, 1e6, allow_nan=False))
def test_numeric_abs_tolerance_is_symmetric(a, b, abs_tol):
    rule = FieldRule("$.x", comparator="numeric", abs_tol=abs_tol)
    assert rule.compare(a, b) == rule.compare(b, a)


@settings(max_examples=examples(200))
@given(st.floats(allow_nan=True) | st.booleans() | st.text(max_size=3), st.integers(-5, 5))
def test_numeric_never_equates_a_bool_or_nan_with_a_number(v, n):
    rule = FieldRule("$.x", comparator="numeric", abs_tol=1e9)
    if isinstance(v, bool) or isinstance(v, str) or (isinstance(v, float) and math.isnan(v)):
        assert rule.compare(v, n) == "changed" and rule.compare(n, v) == "changed"


@settings(max_examples=examples(300))
@given(st.sampled_from(COMPARATORS), JSON)
@example("budget", -18_014_398_509_480_739)   # found by this property: old * 1.0 rounded below old
def test_every_comparator_is_reflexive_on_json(comparator, v):
    rule = FieldRule("$.x", comparator=comparator, order=["A", "B"], pattern=".*")
    if comparator == "pattern":
        assume(isinstance(v, str))
    if comparator == "numeric" and isinstance(v, float):
        assume(math.isfinite(v))
    assert rule.compare(v, v) == "same"


@settings(max_examples=examples(200))
@given(st.sampled_from(COMPARATORS), JSON)
def test_missing_vs_present_is_a_change(comparator, v):
    rule = FieldRule("$.x", comparator=comparator, order=["A", "B"])
    expect = "same" if comparator == "ignore" else "changed"
    assert rule.compare(MISSING, v) == expect and rule.compare(v, MISSING) == expect
    assert rule.compare(MISSING, MISSING) == "same"


@settings(max_examples=examples(200))
@given(st.lists(JSON, max_size=6), st.randoms(use_true_random=False))
def test_set_comparator_ignores_order(items, rnd):
    shuffled = list(items)
    rnd.shuffle(shuffled)
    assert FieldRule("$.x", comparator="set").compare(items, shuffled) == "same"


@settings(max_examples=examples(300))
@given(NUM, NUM, st.floats(0.0, 10.0, allow_nan=False), st.floats(0, 100, allow_nan=False))
@example(-5, -5, 1.5, 0.0)          # an identical negative cost was "changed" when max_ratio > 1
@example(-5, -6, 1.5, 0.0)
def test_budget_never_flags_equal_or_falling_cost(old, new, ratio, tol):
    rule = FieldRule("$.cost", comparator="budget", max_ratio=ratio, abs_tol=tol)
    if new <= old:
        assert rule.compare(old, new) == "same"
    if new > old and new > old * ratio + tol:
        assert rule.compare(old, new) == "changed"
