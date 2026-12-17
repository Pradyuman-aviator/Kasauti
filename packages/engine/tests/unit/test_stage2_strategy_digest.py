"""Stage 2 re-checks the attested strategy definition itself (found by bench.stress10k)."""

import pytest

from bench.stress_gate import attempt, index, signed, stage2, statement
from demo.gate_world import build_world
from kasauti.enforce.extension import KasautiRefusal


def test_legit_strategy_is_allowed():
    w = build_world()
    index(w, signed(w, statement(w)))
    assert attempt(lambda: stage2(w))[0] == "ALLOW"


def test_strategy_redefined_after_verification_is_refused():
    w = build_world()
    index(w, signed(w, statement(w)))
    w.deps.strategies = {**w.deps.strategies,
                         "lin20-5m": {**w.deps.strategies["lin20-5m"], "GrowthFactor": 100}}
    with pytest.raises(KasautiRefusal, match="differs from the one verified"):
        stage2(w)


def test_attested_digest_for_another_definition_is_refused():
    w = build_world()
    st = statement(w)
    st["predicate"]["deployment"]["strategyDigest"] = "0" * 64
    index(w, signed(w, st))
    assert attempt(lambda: stage2(w))[0] == "REFUSE"


def test_unknown_strategy_definition_fails_closed():
    w = build_world()
    index(w, signed(w, statement(w)))
    w.deps.strategies = {}
    assert attempt(lambda: stage2(w))[0] == "REFUSE"
