"""Shared strategies and sizing for the property suite (not a test module)."""

from __future__ import annotations

import os

from hypothesis import strategies as st

PROFILE = os.environ.get("HYPOTHESIS_PROFILE", "ci")
STRESS_FACTOR = 20


def examples(n: int) -> int:
    """Per-test example count: ``n`` in CI, ``STRESS_FACTOR`` x ``n`` under the stress profile."""
    return n * STRESS_FACTOR if PROFILE == "stress" else n


KEYS = st.text(min_size=0, max_size=6)
FINITE = st.floats(allow_nan=False, allow_infinity=False)
SCALARS = st.none() | st.booleans() | st.integers(-(2**64), 2**64) | FINITE | st.text(max_size=8)
ANY_SCALARS = SCALARS | st.floats()  # includes NaN and +/-inf


def json_values(scalars=SCALARS, max_leaves: int = 25) -> st.SearchStrategy:
    """Arbitrary nested JSON-like values (dicts with string keys, lists, scalars)."""
    return st.recursive(
        scalars,
        lambda kids: st.lists(kids, max_size=4) | st.dictionaries(KEYS, kids, max_size=4),
        max_leaves=max_leaves,
    )


JSON = json_values()
WILD_JSON = json_values(ANY_SCALARS)  # NaN / inf allowed


def json_objects(scalars=SCALARS) -> st.SearchStrategy:
    return st.dictionaries(KEYS, json_values(scalars), max_size=5)


@st.composite
def mutated(draw, base, scalars=ANY_SCALARS):
    """``base`` with a few random edits: replace a subtree, delete a key, add a key, change a type."""
    import copy

    cfg = copy.deepcopy(base)
    for _ in range(draw(st.integers(1, 4))):
        # walk to a random container
        node, path = cfg, []
        while isinstance(node, (dict, list)) and node and draw(st.booleans()):
            keys = list(node) if isinstance(node, dict) else list(range(len(node)))
            k = draw(st.sampled_from(keys))
            if not isinstance(node[k], (dict, list)):
                break
            path.append(k)
            node = node[k]
        if not isinstance(node, (dict, list)) or not node:
            continue
        keys = list(node) if isinstance(node, dict) else list(range(len(node)))
        k = draw(st.sampled_from(keys))
        action = draw(st.sampled_from(["replace", "delete", "add", "retype"]))
        if action == "replace":
            node[k] = draw(json_values(scalars, max_leaves=6))
        elif action == "delete":
            del node[k]
        elif action == "add" and isinstance(node, dict):
            node[draw(KEYS)] = draw(json_values(scalars, max_leaves=4))
        else:
            v = node[k]
            node[k] = draw(st.sampled_from([str(v), None, [v], {"v": v}, True, 0, -1, float("nan"),
                                            float("inf"), 10**30, ""]))
    return cfg
