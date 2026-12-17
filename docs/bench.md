# Benchmark (local, SIMULATED traffic)

Seed 0. Gates see a 200-request corpus; ground truth replays a different 3000-request set. Harmful changes: 42. Harmless: 98. Generated in 115.7 s.

Caveat: ground truth uses the contract's own invariants, so this measures replay coverage and decision logic, not whether the contract is right. These are development-set results; the held-out set is reported separately.

Gap found: these mutations were intended as harmful but break no invariant in the demo contract, so the ground truth counts them as harmless: decline_threshold_unit_slip, fallback_inherit_low_limit, step_up_threshold_loosen. The contract doesn't constrain known-device decisions; a real owner would add an invariant.

| Gate | Harmful blocked (recall) | 95% CI (Clopper-Pearson) | Harmless falsely blocked | One-sided 95% upper bound |
|---|---|---|---|---|
| B0 no gate | 0/42 (0%) | 0% to 8% | 0/98 | 3.0% |
| B1 JSON Schema | 10/42 (24%) | 12% to 39% | 20/98 | 28.3% |
| B4 replay, crashes only | 10/42 (24%) | 12% to 39% | 0/98 | 3.0% |
| B6 Kasauti | 42/42 (100%) | 92% to 100% | 8/98 | 14.2% |

Per mutation kind (harmful only):

| Kind | B0 no gate | B1 JSON Schema | B4 replay, crashes only | B6 Kasauti |
|---|---|---|---|---|
| category_removed | 0/10 | 0/10 | 10/10 | 10/10 |
| default_decision_flip | 0/10 | 0/10 | 0/10 | 10/10 |
| fallback_empty | 0/10 | 10/10 | 0/10 | 10/10 |
| fallback_inherit_low_limit | 0/2 | 0/2 | 0/2 | 2/2 |
| velocity_zero_inherit | 0/10 | 0/10 | 0/10 | 10/10 |

Harmless changes that each gate blocked, by kind:

- B1 JSON Schema: decline_threshold_unit_slip (intended bad): 10, step_up_threshold_loosen (intended bad): 10
- B6 Kasauti: fallback_inherit_low_limit (intended bad): 8

## Ten-seed subset (SIMULATED inputs, MEASURED outcomes)

| Seed | Harmful | Harmless | B6 caught | B6 false blocks |
|---|---|---|---|---|
| 0 | 5 | 9 | 5 | 0 |
| 1 | 5 | 9 | 5 | 0 |
| 2 | 5 | 9 | 5 | 0 |
| 3 | 4 | 10 | 4 | 1 |
| 4 | 5 | 9 | 5 | 0 |
| 5 | 4 | 10 | 4 | 1 |
| 6 | 4 | 10 | 4 | 1 |
| 7 | 4 | 10 | 4 | 1 |
| 8 | 4 | 10 | 4 | 1 |
| 9 | 4 | 10 | 4 | 1 |

Total benchmark wall time: 226.8 s (MEASURED).
