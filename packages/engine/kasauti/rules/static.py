"""Stage 1 step 3 (§6.2): static T0/T1 checks per profile, before any replay.

`static_check(profile, content)` returns the static findings for a candidate.
A malformed file is a T0 finding too. Profiles without static rules return [].
"""

from __future__ import annotations

import json
from typing import Any

from kasauti.rules import bot_features
from kasauti.rules.risk_features import StaticValidationError, validate_risk_features


def _structure(profile: str, error: Exception) -> dict[str, Any]:
    return {"kind": "static", "tier": "T0", "id": f"{profile}-structure", "why": str(error), "effect": "BLOCKED"}


def declared_limit(contract_raw: dict[str, Any] | None, name: str, default: int) -> int:
    limits = (contract_raw or {}).get("limits") or {}
    value = limits.get(name, default)
    if type(value) is not int or value < 0:
        raise ValueError(f"contract limit {name} must be a nonnegative integer")
    return value


def static_check(profile: str, content: bytes | dict[str, Any], *, contract_raw: dict[str, Any] | None = None,
                 history: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    try:
        if profile == "risk-features":
            if isinstance(content, dict):
                content = json.dumps(content).encode()
            validate_risk_features(content)
            return []
        if profile == "bot-features":
            limit = declared_limit(contract_raw, "max_features", bot_features.DECLARED_MAX_FEATURES)
            return bot_features.static_findings(content, max_features=limit, history=history)
    except StaticValidationError as error:
        return [_structure(profile, error)]
    return []


def blocking(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [f for f in findings if f["effect"] == "BLOCKED"]
