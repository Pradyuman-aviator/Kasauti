"""Four configuration states and their reconciler.

Design doc: §7.10. Issue: #38 (part 1: the reconciler; hardening is separate).

For each (app, env, profile) Kasauti tracks:

- DESIRED:   the version someone asked to deploy (broker deployment intents)
- VALIDATED: versions with a valid attestation for this environment
- DEPLOYED:  the version AppConfig reports COMPLETE
- SERVED:    the versions consumers actually used (served-version telemetry)

`states.reconcile` compares them and returns mismatches; `states.lpg_eligible`
decides whether a deployed snapshot may become last-proven-good. Both are pure
(no AWS calls). `aws_reader` reads the four states from AppConfig and the
DynamoDB table and holds the scheduled Lambda handler.
"""

from kasauti.reconcile.states import (
    Deployment,
    LpgDecision,
    Mismatch,
    ServedRecord,
    grace_period_s,
    lpg_eligible,
    reconcile,
)

__all__ = ["Deployment", "LpgDecision", "Mismatch", "ServedRecord", "grace_period_s", "lpg_eligible",
           "reconcile"]
