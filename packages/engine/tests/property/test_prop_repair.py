"""Properties of corrective repair (kasauti/repair/{ddmin,hitting_set,search}.py).

7. Minimality, checked against brute force. A synthetic service fails (crashes) iff every edit
   of some hidden conflict is present -- edits that only break things together. For small random
   edit sets and conflicts, the full repair search returns options that each fix the failure
   (re-verified PASS), each inclusion-minimal, and the first is minimum-size over all subsets.
   ddmin and the hitting-set solver are also checked on their own against brute force.
"""

from __future__ import annotations

import itertools

from hypothesis import example, given, settings
from hypothesis import strategies as st
from prop_support import examples

from kasauti.compare.contract import Contract
from kasauti.configaccess import get_config
from kasauti.diff.units import apply_units, diff
from kasauti.repair.ddmin import ddmin
from kasauti.repair.hitting_set import minimum_hitting_set
from kasauti.repair.search import repair
from kasauti.verify.engine import VerifyInput, verify

CONTRACT = Contract.from_dict({"profile": "p", "consumer": "svc", "critical": True,
                               "fields": {"$.ok": {"comparator": "exact", "critical": True}}})
CORPUS = [{"id": "r1"}, {"id": "r2"}]


def _broken(present: frozenset[str], conflicts: list[frozenset[str]]) -> bool:
    return any(c <= present for c in conflicts)


def _handler_for(conflicts: list[frozenset[str]]):
    def handler(event, context=None):
        cfg = get_config("p")
        present = frozenset(k for k, v in cfg.items() if v == 1)
        if _broken(present, conflicts):
            raise RuntimeError("interacting edits")
        return {"statusCode": 200, "body": {"ok": True}}
    return handler


@st.composite
def edit_sets(draw, max_edits: int = 7):
    n = draw(st.integers(1, max_edits))
    names = [f"e{i}" for i in range(n)]
    conflicts = draw(st.lists(st.frozensets(st.sampled_from(names), min_size=1, max_size=3),
                              min_size=1, max_size=4))
    return names, conflicts


def _min_fix_size(names: list[str], conflicts: list[frozenset[str]]) -> int:
    for k in range(len(names) + 1):
        for revert in itertools.combinations(names, k):
            if not _broken(frozenset(names) - set(revert), conflicts):
                return k
    raise AssertionError("reverting everything always fixes")


@settings(max_examples=examples(60))
@given(edit_sets())
@example((["e0", "e1", "e2"], [frozenset({"e0", "e1"}), frozenset({"e1", "e2"})]))
@example((["e0", "e1", "e2", "e3"], [frozenset({"e0", "e1"}), frozenset({"e2", "e3"})]))
@example((["e0"], [frozenset({"e0"})]))
def test_repair_options_fix_and_are_minimum(case):
    names, conflicts = case
    baseline = {n: 0 for n in names}
    candidate = {n: 1 for n in names}
    inp = VerifyInput(handler=_handler_for(conflicts), profile="p", baseline=baseline, candidate=candidate,
                      corpus=CORPUS, contract=CONTRACT)
    assert verify(inp).verdict == "BLOCKED"
    rep = repair(inp)
    assert rep.options, rep.to_json()
    best = _min_fix_size(names, conflicts)
    for o in rep.options:
        kept = frozenset(names) - set(o.revert)
        assert not _broken(kept, conflicts)                   # it fixes the failure
        assert o.verdict == "PASS"                            # and the engine agrees on re-verify
        assert o.config == {n: int(n in kept) for n in names}
        for r in o.revert:                                    # inclusion-minimal: every revert is needed
            assert _broken(kept | {r}, conflicts), (o.revert, r)
    assert len(rep.options[0].revert) == best == min(len(o.revert) for o in rep.options)
    # every reported conflict is a real one: all present breaks it, dropping any edit fixes it
    for c in rep.conflicts:
        assert _broken(frozenset(c), conflicts)
        assert all(not _broken(frozenset(c) - {x}, conflicts) for x in c)


@settings(max_examples=examples(300))
@given(edit_sets(max_edits=10))
def test_ddmin_returns_a_one_minimal_failing_subset(case):
    names, conflicts = case
    calls = []

    def fails(sub):
        calls.append(sub)
        return _broken(frozenset(sub), conflicts)

    out = ddmin(names, fails, max_tests=10_000)
    assert _broken(frozenset(out), conflicts)
    for x in out:                                             # 1-minimal: removing any one element passes
        assert not _broken(frozenset(out) - {x}, conflicts)
    assert len(set(out)) == len(out) and set(out) <= set(names)


@settings(max_examples=examples(300))
@given(st.lists(st.frozensets(st.integers(0, 7), min_size=1, max_size=4), min_size=1, max_size=6),
       st.dictionaries(st.integers(0, 7), st.sampled_from([0.5, 1.0, 2.0, 3.0, 10.0])))
def test_minimum_hitting_set_matches_brute_force(conflicts, weights):
    hs = minimum_hitting_set(conflicts, weights)
    universe = sorted(set().union(*conflicts))

    def w(s):
        return sum(weights.get(u, 1.0) for u in s)

    best = min(w(s) for k in range(1, len(universe) + 1) for s in itertools.combinations(universe, k)
               if all(set(s) & c for c in conflicts))
    assert hs is not None and hs.exact
    assert all(hs.units & c for c in conflicts)
    assert abs(hs.weight - best) < 1e-9 and abs(w(hs.units) - hs.weight) < 1e-9


@settings(max_examples=examples(200))
@given(st.lists(st.frozensets(st.integers(0, 6), min_size=1, max_size=3), min_size=1, max_size=4),
       st.lists(st.frozensets(st.integers(0, 6), min_size=1, max_size=3), max_size=3))
def test_hitting_set_respects_exclusions(conflicts, exclude):
    hs = minimum_hitting_set(conflicts, {}, exclude=exclude)
    if hs is not None:
        assert all(hs.units & c for c in conflicts)
        assert not any(e <= hs.units for e in exclude)


@settings(max_examples=examples(60))
@given(st.data())
def test_repair_keeps_dotted_and_nested_keys_apart(data):
    """Regression: ("a.b",) and ("a", "b") shared the unit id "a.b", so repair dropped an edit."""
    bad = data.draw(st.sampled_from(["flat", "nested"]))

    def handler(event, context=None):
        cfg = get_config("p")
        if (cfg["a.b"] if bad == "flat" else cfg["a"]["b"]) == 1:
            raise RuntimeError("bad edit")
        return {"statusCode": 200, "body": {"ok": True}}

    base, cand = {"a.b": 0, "a": {"b": 0}}, {"a.b": 1, "a": {"b": 1}}
    assert len({u.id for u in diff(base, cand)}) == 2
    rep = repair(VerifyInput(handler=handler, profile="p", baseline=base, candidate=cand, corpus=CORPUS,
                             contract=CONTRACT))
    assert rep.options and rep.options[0].verdict == "PASS" and rep.options[0].kept == 1
    good = {"a.b": 0, "a": {"b": 1}} if bad == "flat" else {"a.b": 1, "a": {"b": 0}}
    assert rep.options[0].config == good
    assert apply_units(base, diff(base, good)) == good
