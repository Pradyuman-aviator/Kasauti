"""Static T0/T1 checks for the bot-features profile (§7.7; scenario S1).

T0 (declared, blocks, never overridden): the file is well formed, the feature
list is never empty, and its length is at most the consumer's declared limit
(`limits.max_features` in the contract; 200 for `bot_score`).

T1 (structural-mined, blocks, overridable by a non-author approver): feature
names are unique. The rule is only in force when it was mined from at least
five good versions with zero violations, as §7.7 requires; with less history
it is not emitted at all.

The historical maximum length (107 here) is a T3 observation and never blocks:
the hard limit is the declared one.
"""

from __future__ import annotations

import base64
import json
import math
from collections import Counter
from dataclasses import dataclass
from typing import Any

from kasauti.rules.risk_features import StaticValidationError, _reject_constant, _unique_object

DECLARED_MAX_FEATURES = 200      # bot_score preallocates 200 slots (contract limits.max_features)
T1_MIN_SUPPORT = 5               # §7.7: mined over >= 5 good versions


def _finding(tier: str, rule_id: str, why: str, **extra: Any) -> dict[str, Any]:
    return {"kind": "static", "tier": tier, "id": rule_id, "why": why, "effect": "BLOCKED",
            "label": "MEASURED", **extra}


def _parse(content: bytes | dict[str, Any]) -> Any:
    if isinstance(content, dict):
        return content
    try:
        return json.loads(content.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise StaticValidationError("Configuration must be valid UTF-8 JSON") from error


def _names(config: dict[str, Any]) -> list[str]:
    return [f["name"] for f in config["features"]]


@dataclass(frozen=True)
class UniqueNames:
    """T1 uniqueness of `features[].name`, with its mining evidence."""
    support: int
    violations: int

    @property
    def enforced(self) -> bool:
        return self.support >= T1_MIN_SUPPORT and self.violations == 0

    def finding(self, config: dict[str, Any]) -> dict[str, Any] | None:
        dupes = sorted(name for name, k in Counter(_names(config)).items() if k > 1)
        if not dupes or not self.enforced:
            return None
        return _finding("T1", "bot-features-unique-names",
                        f"{len(dupes)} feature names appear more than once (e.g. {', '.join(dupes[:3])})",
                        field="features[].name", duplicates=len(dupes),
                        observations=self.support, overridable=True)


def mine_unique_names(history: list[dict[str, Any]]) -> UniqueNames:
    """Mine the uniqueness rule from good versions (each must already pass T0)."""
    violations = 0
    for version in history:
        check_t0(version)
        names = _names(version)
        violations += len(names) != len(set(names))
    return UniqueNames(support=len(history), violations=violations)


def check_t0(config: Any, *, max_features: int = DECLARED_MAX_FEATURES) -> list[dict[str, Any]]:
    """Raise StaticValidationError on a malformed file; return T0 findings for limit breaches."""
    if not isinstance(config, dict):
        raise StaticValidationError("Configuration must be an object")
    features = config.get("features")
    if not isinstance(features, list) or not features:
        raise StaticValidationError("features must be a nonempty list")
    for feature in features:
        if not isinstance(feature, dict) or not isinstance(feature.get("name"), str) or not feature["name"]:
            raise StaticValidationError("Each feature must be an object with a nonempty name")
        signal = feature.get("signal")
        if type(signal) is not int or signal < 0:
            raise StaticValidationError("Each feature signal must be a nonnegative integer index")
        weight = feature.get("weight")
        if type(weight) not in (int, float) or not math.isfinite(weight):
            raise StaticValidationError("Each feature weight must be a finite number")
    if len(features) > max_features:
        return [_finding("T0", "bot-features-max-features",
                         f"{len(features)} features > declared consumer limit {max_features}",
                         field="features", observed=len(features), limit=max_features, overridable=False)]
    return []


def static_findings(content: bytes | dict[str, Any], *, max_features: int = DECLARED_MAX_FEATURES,
                    history: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """All static findings for a candidate: T0 always, T1 when history supports it.

    A malformed file raises StaticValidationError (also T0).
    """
    config = _parse(content)
    findings = check_t0(config, max_features=max_features)
    if history:
        unique = mine_unique_names(history).finding(config)
        if unique is not None:
            findings.append(unique)
        longest = max(len(v["features"]) for v in history)
        if len(config["features"]) > longest:
            findings.append({"kind": "static", "tier": "T3", "id": "bot-features-historical-length",
                             "why": f"{len(config['features'])} features > historical max {longest} (advisory)",
                             "effect": "PASS", "label": "MEASURED"})
    return findings


def validate_bot_features(content: bytes, *, max_features: int = DECLARED_MAX_FEATURES) -> None:
    """Environment-independent check for the AppConfig Lambda validator (slot 2): T0 only."""
    for finding in static_findings(content, max_features=max_features):
        if finding["effect"] == "BLOCKED":
            raise StaticValidationError(finding["why"])


def appconfig_validator(event: dict[str, Any], context: Any = None) -> None:
    """Raise on invalid content so AppConfig rejects the candidate."""
    try:
        content = base64.b64decode(event["content"], validate=True)
    except (KeyError, TypeError, ValueError) as error:
        raise StaticValidationError("AppConfig content must be base64 encoded") from error
    validate_bot_features(content)
