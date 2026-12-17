"""Gather → matrix → prove → broker → observe → learn (§8.2).

attest_target(content, version, purpose) must create a signed attestation
bound to the current environment/baseline and deployment strategy.
"""
import json
from copy import deepcopy

from kasauti.broker.broker import BrokerRefusal
from kasauti.investigate.matrix import failed, investigate_matrix
from kasauti.investigate.recover import check_recovery, rollback_grade
from kasauti.investigate.target import prove_target


def investigate(capsules, snapshots, handlers, history, regression_corpus, *,
                broker, attest_target, deployment, metrics, failure=failed):
    # Repeated copies of a captured request cannot manufacture independent evidence.
    gathered, seen = [], set()
    for capsule in capsules:
        key = json.dumps(capsule["request"], sort_keys=True)
        if key not in seen:
            seen.add(key)
            gathered.append(deepcopy(capsule))
    matrix = investigate_matrix(gathered, snapshots, handlers, failure)
    result = {"label": "SIMULATED", "matrix": matrix, "action": "NO_ROLLBACK"}
    if matrix["verdict"] not in ("DATA_PROVEN", "INTERACTION"):
        return result
    target = prove_target(gathered, regression_corpus, history, handlers["current"], failure)
    result["target"] = target
    if target["verdict"] == "ESCALATE":
        result["action"] = "ESCALATE"
        return result
    grade = rollback_grade(matrix, target)
    result["grade"] = grade
    if grade["verdict"] != "AUTOMATIC":
        result["action"] = "HUMAN_REQUIRED"
        return result
    chosen = target["target"]
    config = chosen["snapshot"][deployment["profile"]]["data"]
    content = json.dumps(config, sort_keys=True).encode()
    try:
        attestation = attest_target(content, chosen["version"], purpose="rollback")
        action = broker.deploy(**deployment, content=content, version=chosen["version"])
    except BrokerRefusal as exc:
        result.update(action="ESCALATE", error=str(exc))
        return result
    result.update(action=action.state, action_id=action.action_id, attestation=attestation)
    if action.state != "SUBMITTED":
        result["action"] = "ESCALATE"
        return result
    result["recovery"] = check_recovery(**metrics)
    added = 0
    for capsule in gathered:
        if capsule["request"] not in regression_corpus:
            regression_corpus.append(deepcopy(capsule["request"]))
            added += 1
    result["learned"] = added
    return result
