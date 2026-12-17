# Local investigation

These modules implement the replay and rollback flow from design sections §6.5,
§8.1 and §8.2 for issue #29. Demonstrations and returned evidence are SIMULATED.

- Capsules contain a request dictionary, a historical failed flag, and optional
  recorded dependency_errors. The historical flag never substitutes for replay.
- Matrix snapshots use the existing config_override format and the names
  post-change and last-proven-good. Handlers are current and previous.
- Each cell contains per-capsule evidence from three replays. Exceptions from
  replay infrastructure and any differing observations produce uncertainty.
  Handler crashes, server errors and response.body.failed are failures.
  An application can supply its own failure predicate.
- Classification precedence is uncertainty, dependency evidence, identical
  failing requests in every cell, interaction, code, then data. Interaction is
  checked before data because the stated data threshold otherwise overlaps it.
- Rollback history is an explicitly ordered list of version/snapshot pairs,
  newest target first. Targets must pass incident and regression requests in
  every replay. Exhausting history escalates.
- Automatic rollback is restricted to stable DATA_PROVEN findings where every
  capsule fails on current code/new config and passes on current code/old config.
  At least five distinct requests are required. The workflow deduplicates them.
  Interaction findings require a human even with a proven target.
- The workflow accepts a broker, deployment coordinates and an attestation
  callback. It requests purpose rollback only after proving the target and
  checking the evidence grade. The callback must bind the signed statement to
  the actual baseline, environment and strategy. The local demo supplies the
  existing gate world and FakeAppConfig.
- Recovery metrics cover the post-rollback interval. Class metrics contain
  requests and failures. Missing classes, incomplete datapoints, short windows,
  insufficient clean traffic or insufficient target-version traffic leave
  recovery unverified.
- On a submitted rollback, gathered incident requests are added to the caller's
  regression corpus even when observation is still incomplete. The demo passes
  that corpus back into the existing verify engine for the second push.

Handlers must be replay-safe. Configs and requests are copied for each run, but
arbitrary process globals or external side effects are not isolated by run_one.
The regression corpus is an in-memory list supplied by the caller. Durable
storage, alarm ingestion and live observation collection are deployment concerns.
