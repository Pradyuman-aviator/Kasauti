"""Incident replay matrix (§6.5, §8.1).

Capsules are {request: {...}, failed: bool, dependency_errors: optional list}.
Snapshots use config_override's profile/version/data shape. failure may be
injected for application-specific semantics; historical failed flags are never
used as replay outcomes.
"""
from copy import deepcopy

from kasauti.verify.local_replay import run_one


def failed(response):
    return bool(response.exception or (response.status is not None and response.status >= 500)
                or response.body.get("failed", False))


def replay(handler, request, snapshot, failure=failed):
    runs = []
    for _ in range(3):
        try:
            response = run_one(handler, deepcopy(request), deepcopy(snapshot))
            runs.append({"failed": bool(failure(response)), "response": response.to_json()})
        except Exception as exc:
            runs.append({"failed": None, "error": type(exc).__name__})
    stable = all("error" not in run for run in runs) and all(run == runs[0] for run in runs)
    return {"stable": stable, "failed": runs[0]["failed"] if stable else None, "runs": runs}


def investigate_matrix(capsules, snapshots, handlers, failure=failed):
    """Classify stable replay outcomes; interaction takes precedence over data."""
    capsules = list(capsules)
    cells = {
        code: {config: [replay(handler, capsule["request"], snap, failure) for capsule in capsules]
               for config, snap in snapshots.items()}
        for code, handler in handlers.items()
    }
    n = len(capsules)
    stable = all(item["stable"] for configs in cells.values() for items in configs.values() for item in items)
    verdict = "INCONCLUSIVE"
    if stable and n >= 5:
        current_new = {i for i, r in enumerate(cells["current"]["post-change"]) if r["failed"]}
        current_old = {i for i, r in enumerate(cells["current"]["last-proven-good"]) if r["failed"]}
        previous_new = {i for i, r in enumerate(cells["previous"]["post-change"]) if r["failed"]}
        previous_old = {i for i, r in enumerate(cells["previous"]["last-proven-good"]) if r["failed"]}
        if any(c.get("failed") and c.get("dependency_errors") for c in capsules):
            verdict = "DEPENDENCY_SUSPECTED"
        elif current_new and current_new == current_old == previous_new == previous_old:
            verdict = "REQUEST_DEPENDENT"
        elif current_new and not (current_old or previous_new or previous_old):
            verdict = "INTERACTION"
        elif current_old and not previous_old:
            verdict = "CODE_PROVEN"
        elif len(current_new) * 10 >= n * 9 and not current_old:
            verdict = "DATA_PROVEN"
    return {"verdict": verdict, "cells": cells, "capsules": n, "stable": stable, "label": "SIMULATED"}
