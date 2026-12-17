"""Rollback evidence and observation thresholds (§8.1, §8.2)."""
from decimal import ROUND_CEILING, Decimal
from math import isfinite


def _count(value):
    return type(value) is int and value >= 0


def rollback_grade(matrix, target):
    """Only fully reproduced data failures can automatically change config."""
    cells = matrix["cells"]
    bad = cells["current"]["post-change"]
    good = cells["current"]["last-proven-good"]
    verified = sum(r["stable"] and len(r["runs"]) == 3
                   and all(run["failed"] is True for run in r["runs"]) for r in bad)
    old_clean = all(r["stable"] and len(r["runs"]) == 3
                    and all(run["failed"] is False for run in r["runs"]) for r in good)
    automatic = (matrix["verdict"] == "DATA_PROVEN" and matrix["stable"] and len(bad) >= 5
                 and verified == len(bad) and old_clean and target["verdict"] == "REPLAY_PROVEN")
    return {"verdict": "AUTOMATIC" if automatic else "HUMAN_REQUIRED",
            "verified": verified, "total": len(bad), "runs_required": 3}


def check_recovery(*, window_seconds, poll_interval_seconds, missing_datapoints,
                   affected_classes, class_metrics, target_requests, total_requests, p_max=0.01):
    """Metrics are counts since rollback, per affected class, plus served versions."""
    probability = Decimal(str(p_max))
    if not probability.is_finite() or not 0 < probability <= 1:
        raise ValueError("p_max must be finite and in (0, 1]")
    needed = int((Decimal(3) / probability).to_integral_value(rounding=ROUND_CEILING))
    required_window = max(600, 2 * poll_interval_seconds)
    reasons, observations = [], {}
    if (not isfinite(window_seconds) or not isfinite(poll_interval_seconds)
            or poll_interval_seconds <= 0 or window_seconds < required_window):
        reasons.append("observation window too short or invalid poll interval")
    if not _count(missing_datapoints) or missing_datapoints != 0:
        reasons.append("missing datapoints")
    if not affected_classes:
        reasons.append("no affected classes supplied")
    for name in affected_classes:
        metric = class_metrics.get(name)
        seen = metric.get("requests", 0) if metric else 0
        failures = metric.get("failures") if metric else None
        observations[name] = {"seen": seen, "needed": needed, "failures": failures,
                              "message": f"{seen} seen, {needed} needed"}
        if metric is None or not _count(seen) or not _count(failures) or seen < needed or failures != 0:
            reasons.append(f"insufficient clean traffic for {name}")
    if not (_count(total_requests) and _count(target_requests)
            and total_requests > 0 and 0 <= target_requests <= total_requests
            and target_requests * 100 >= total_requests * 99):
        reasons.append("target served on fewer than required requests")
    return {"verdict": "RECOVERY_UNVERIFIED" if reasons else "VERIFIED",
            "classes": observations, "required_window_seconds": required_window,
            "reasons": reasons, "label": "SIMULATED"}
