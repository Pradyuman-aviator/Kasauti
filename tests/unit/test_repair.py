from kasauti.repair.ddmin import ddmin
from kasauti.repair.hitting_set import minimum_hitting_set


def test_ddmin_finds_interacting_pair():
    units = list(range(154))
    fails = lambda s: 3 in s and 97 in s  # noqa: E731
    assert sorted(ddmin(units, fails)) == [3, 97]


def test_ddmin_single_cause():
    assert ddmin(list(range(40)), lambda s: 17 in s) == [17]


def test_hitting_set_prefers_cheapest_and_skips_excluded():
    conflicts = [{"a", "b"}]
    w = {"a": 1.0, "b": 10.0}
    first = minimum_hitting_set(conflicts, w)
    assert first.units == {"a"} and first.exact
    second = minimum_hitting_set(conflicts, w, exclude=[first.units])
    assert second.units == {"b"}
    assert minimum_hitting_set(conflicts, w, exclude=[first.units, second.units]) is None


def test_hitting_set_covers_two_conflicts_with_one_shared_unit():
    hs = minimum_hitting_set([{"a", "b"}, {"b", "c"}], {})
    assert hs.units == {"b"}
