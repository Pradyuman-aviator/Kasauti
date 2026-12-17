"""Environment-independent static validation for the risk-features profile."""

from __future__ import annotations

import base64
import json
import math
from typing import Any


class StaticValidationError(ValueError):
    """A configuration failed a structural or semantic rule."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise StaticValidationError("Configuration contains a duplicate object key")
        result[key] = value
    return result


def _reject_constant(value: str) -> Any:
    raise StaticValidationError(f"Configuration contains invalid JSON constant {value}")


def validate_risk_features(content: bytes) -> None:
    """Validate the scoring handler's inputs and threshold ordering."""
    try:
        config = json.loads(content.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise StaticValidationError("Configuration must be valid UTF-8 JSON") from error

    if not isinstance(config, dict):
        raise StaticValidationError("Configuration must be an object")
    categories = config.get("categories")
    if not isinstance(categories, dict) or not categories:
        raise StaticValidationError("categories must be a nonempty object")
    device = config.get("device_rules")
    new_device = device.get("new_device") if isinstance(device, dict) else None
    if not isinstance(new_device, dict):
        raise StaticValidationError("device_rules.new_device must be an object")
    limit = new_device.get("velocity_limit_per_hour")
    if type(limit) is not int or limit < 0:
        raise StaticValidationError("The new-device velocity limit must be a nonnegative integer")
    if new_device.get("fallback") not in ("step_up", "inherit"):
        raise StaticValidationError("The new-device fallback is invalid")

    for category in categories.values():
        if not isinstance(category, dict):
            raise StaticValidationError("Each category must be an object")
        thresholds = [category.get(field) for field in ("base_risk", "step_up_threshold", "decline_threshold")]
        if any(type(value) not in (int, float) or not 0 <= value <= 1 or not math.isfinite(value)
               for value in thresholds):
            raise StaticValidationError("Category thresholds must be finite numbers between zero and one")
        base, step_up, decline = thresholds
        if not base <= step_up <= decline:
            raise StaticValidationError("Category thresholds must be in ascending order")
        if category.get("default_decision") not in ("APPROVE", "STEP_UP", "DECLINE"):
            raise StaticValidationError("The category default decision is invalid")


def appconfig_validator(event: dict[str, Any], context: Any = None) -> None:
    """Raise on invalid content so AppConfig rejects the candidate."""
    try:
        content = base64.b64decode(event["content"], validate=True)
    except (KeyError, TypeError, ValueError) as error:
        raise StaticValidationError("AppConfig content must be base64 encoded") from error
    validate_risk_features(content)
