"""Prove rollback targets, newest candidate first (§8.1)."""
from kasauti.investigate.matrix import failed, replay


def prove_target(capsules, regression_corpus, snapshots, handler, failure=failed):
    """snapshots is an ordered list of {version, snapshot}; caller orders history."""
    requests = [c["request"] for c in capsules] + list(regression_corpus)
    walk = []
    for candidate in snapshots:
        evidence = [replay(handler, request, candidate["snapshot"], failure) for request in requests]
        proven = bool(evidence) and all(r["stable"] and r["failed"] is False for r in evidence)
        version = candidate["version"]
        message = (f"snapshot {version} replay-proven -> target" if proven
                   else f"snapshot {version} fails or is uncertain -> skipped")
        walk.append({"version": version, "proven": proven, "message": message, "evidence": evidence})
        if proven:
            return {"verdict": "REPLAY_PROVEN", "target": candidate, "walk": walk}
    return {"verdict": "ESCALATE", "target": None, "walk": walk}
