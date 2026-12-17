from dataclasses import replace

import pytest

from demo.scenarios_local import n1_input
from kasauti.corpus.sample import Captured, capture, discovery_set, estimation_sample
from kasauti.verify.engine import verify


def _captured():
    return [Captured({"id": i}, "rare" if i == 0 else "common", 0.1 if i == 0 else 0.5) for i in range(6)]


def test_weighted_sample_refills_after_a_stratum_hits_capacity():
    rows = estimation_sample(_captured(), 4, seed=10)
    assert rows == estimation_sample(_captured(), 4, seed=10)
    assert len(rows) == 4
    assert [p for _, p, s in rows if s == "rare"] == [0.1]
    assert [p for _, p, s in rows if s == "common"] == pytest.approx([0.3] * 3)
    assert len(estimation_sample(_captured(), 100)) == 6


def test_sampling_rejects_invalid_probabilities_and_inadequate_budgets():
    assert estimation_sample(_captured(), 0) == []
    with pytest.raises(ValueError, match="one request"):
        estimation_sample(_captured(), 1)
    with pytest.raises(ValueError, match="positive capture"):
        estimation_sample([Captured({}, "class", 0)], 1)
    with pytest.raises(ValueError, match="between zero and one"):
        capture([{}], lambda _: "class", lambda _: float("nan"))


def test_discovery_prioritizes_regressions_then_new_paths():
    rows = [Captured({"id": i, "paths": paths}, "a" if i < 3 else "b", 1) for i, paths in enumerate(
        [("x",), ("x",), ("x", "y"), ("z",), ()]
    )]
    selected = discovery_set(
        rows, lambda r: r["id"] == 1, 3,
        is_regression=lambda r: r["id"] == 0,
        changed_paths=lambda r: r["paths"],
    )
    assert selected[0]["id"] == 0
    assert {r["id"] for r in selected} == {0, 2, 3}
    assert len({r["id"] == 0 for r in discovery_set(_captured(), lambda _: False, 2)}) == 2


def test_verdict_coverage_counts_each_class_and_empty_corpus():
    inp = n1_input(n=5)
    counts = {}
    for request in inp.corpus:
        cls = inp.request_class(request)
        counts[cls] = counts.get(cls, 0) + 1
    assert verify(inp).record["coverage"] == {"requests": 5, "requests_by_class": counts, "label": "MEASURED"}
    assert verify(replace(inp, corpus=[])).record["coverage"]["requests_by_class"] == {}
