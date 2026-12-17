"""B2: developer unit tests for the risk-features config. FROZEN.

These assertions were written from the service spec only (the score_payment
docstring and the config's documented fields: thresholds are probabilities,
step-up comes before decline, fallback is `step_up` or `inherit`, the
velocity limit is a non-negative count, every merchant category code the
service serves has an entry). They were NOT written from the benchmark
scenarios or the mutation generator, and must not be edited to chase the
benchmark: a team's unit tests are written before the bad change exists.

A config is blocked if any assertion fails. Nothing here replays traffic.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from demo.chillar_pay import data

DECISIONS = ("APPROVE", "STEP_UP", "DECLINE")
FALLBACKS = ("step_up", "inherit")


def _rule(cfg: dict[str, Any]) -> dict[str, Any]:
    return cfg["device_rules"]["new_device"]


def check_velocity_limit_is_non_negative_int(cfg: dict[str, Any]) -> None:
    v = _rule(cfg)["velocity_limit_per_hour"]
    assert isinstance(v, int) and not isinstance(v, bool) and v >= 0


def check_fallback_is_known(cfg: dict[str, Any]) -> None:
    assert _rule(cfg)["fallback"] in FALLBACKS


def check_every_merchant_category_present(cfg: dict[str, Any]) -> None:
    assert set(data.category_names()) <= set(cfg["categories"])


def check_thresholds_are_probabilities(cfg: dict[str, Any]) -> None:
    for c in cfg["categories"].values():
        for key in ("base_risk", "step_up_threshold", "decline_threshold"):
            assert isinstance(c[key], (int, float)) and 0 <= c[key] <= 1


def check_step_up_below_decline(cfg: dict[str, Any]) -> None:
    for c in cfg["categories"].values():
        assert c["step_up_threshold"] < c["decline_threshold"]


def check_default_decision_is_known(cfg: dict[str, Any]) -> None:
    for c in cfg["categories"].values():
        assert c["default_decision"] in DECISIONS


CHECKS: list[Callable[[dict[str, Any]], None]] = [
    check_velocity_limit_is_non_negative_int,
    check_fallback_is_known,
    check_every_merchant_category_present,
    check_thresholds_are_probabilities,
    check_step_up_below_decline,
    check_default_decision_is_known,
]


def failures(cfg: dict[str, Any]) -> list[str]:
    """Names of the failing assertions (a malformed config fails the check that touched it)."""
    out = []
    for check in CHECKS:
        try:
            check(cfg)
        except (AssertionError, KeyError, TypeError, AttributeError):
            out.append(check.__name__)
    return out


def b2_unit_tests(cfg: dict[str, Any]) -> bool:
    """True = blocked."""
    return bool(failures(cfg))
