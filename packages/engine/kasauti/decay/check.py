"""Dormant setting replay (§7.15).

Results map setting paths to version records with status, activation value and
per-request evidence. The supplied versions are the live versions.
"""
from copy import deepcopy

from kasauti.compare.contract import MISSING, get_path
from kasauti.compare.expr import evaluate
from kasauti.verify.local_replay import run_one, snapshot


def check_dormant(handler_by_code_version, profile, config, dormant_settings, corpus):
    results = {}
    corpus = list(corpus)
    for setting in dormant_settings:
        path, value = setting["path"], setting["value"]
        forced = deepcopy(config)
        parts = path.removeprefix("$.").split(".")
        parent = forced
        for part in parts[:-1]:
            parent = parent.setdefault(part, {})
        parent[parts[-1]] = deepcopy(value)
        versions = {}
        for version, handler in handler_by_code_version.items():
            evidence = []
            for index, request in enumerate(corpus):
                response = run_one(handler, deepcopy(request), snapshot(profile, deepcopy(forced), version))
                item = {"request": request.get("payment_id", request.get("id", index)),
                        "response": response.to_json()}
                if response.exception:
                    item.update(status="BROKEN", why="handler crashed")
                else:
                    context = {**request, **response.body, "request": request,
                               "response": response.body, "config": forced}
                    try:
                        works = bool(evaluate(setting["expect"], context))
                        item.update(status="WORKS" if works else "BROKEN", why="expectation evaluated")
                    except Exception as exc:
                        item.update(status="INCONCLUSIVE", why=f"expectation error: {type(exc).__name__}")
                evidence.append(item)
            statuses = {item["status"] for item in evidence}
            status = ("BROKEN" if "BROKEN" in statuses else
                      "INCONCLUSIVE" if not evidence or "INCONCLUSIVE" in statuses else "WORKS")
            versions[version] = {"status": status, "value": deepcopy(value), "evidence": evidence}
        results[path] = versions
    return results


def blocks_activation(config_candidate, decay_results):
    """Return a BLOCKED reason, or None. Compare the tested value, not truthiness."""
    failures = []
    for path, versions in decay_results.items():
        candidate = get_path(config_candidate, path)
        if candidate is MISSING:
            continue
        for version, result in versions.items():
            if result["status"] == "BROKEN" and type(candidate) is type(result["value"]) and candidate == result["value"]:
                failures.append({"path": path, "code_version": version, "evidence": result["evidence"]})
    if failures:
        return {"kind": "decay", "effect": "BLOCKED", "why": "activation is broken for live code",
                "failures": failures}
    return None
