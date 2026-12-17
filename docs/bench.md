# Benchmark (local, SIMULATED traffic, MEASURED outcomes)

Main seed 0: 70 mutations built as harmful + 70 built as benign. Gates see a 200-request corpus; ground truth replays a different 3000-request set. Harmful changes (by ground truth): 42. Harmless: 98.

Reproduce: `python -m bench.harness` (full suite, writes this file and `docs/bench.json`). Total wall time 151.4 s (MEASURED).

## Main table (seed 0)

Every number is MEASURED by replay on SIMULATED traffic, except the last column, which is SIMULATED (a modelled rollout). "Wrong decisions served" counts HTTP-200 responses that break a contract invariant and reach users when the gate is used alone: a change the gate passes rolls out at 20%/min over the 3000-request held traffic; for B5 the rollout stops when its error-rate alarm fires.

| Gate | Harmful blocked (recall) | 95% CI (Clopper-Pearson) | Harmless falsely blocked | One-sided 95% upper bound | SIMULATED wrong decisions served |
|---|---|---|---|---|---|
| B0 no gate | 0/42 (0%) | 0% to 8% | 0/98 | 3.0% | 1312 |
| B1 JSON Schema | 10/42 (24%) | 12% to 39% | 20/98 | 28.3% | 902 |
| B2 unit tests (spec only) | 20/42 (48%) | 32% to 64% | 20/98 | 28.3% | 902 |
| B3 historical invariants | 42/42 (100%) | 92% to 100% | 28/98 | 37.0% | 0 |
| B4 replay, crashes only | 10/42 (24%) | 12% to 39% | 0/98 | 3.0% | 1312 |
| B5 alarm rollback | 10/42 (24%) | 12% to 39% | 0/98 | 3.0% | 1312 |
| B6 Kasauti | 42/42 (100%) | 92% to 100% | 8/98 | 14.2% | 0 |

For B5, "blocked" means the alarm fired and the rollout was rolled back; it is not a pre-deploy gate, so it never stops the first minute of traffic.

## Per mutation kind (harmful only, seed 0)

| Kind | B0 no gate | B1 JSON Schema | B2 unit tests (spec only) | B3 historical invariants | B4 replay, crashes only | B5 alarm rollback | B6 Kasauti |
|---|---|---|---|---|---|---|---|
| category_removed | 0/10 | 0/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| default_decision_flip | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 | 0/10 | 10/10 |
| fallback_empty | 0/10 | 10/10 | 10/10 | 10/10 | 0/10 | 0/10 | 10/10 |
| fallback_inherit_low_limit | 0/2 | 0/2 | 0/2 | 2/2 | 0/2 | 0/2 | 2/2 |
| velocity_zero_inherit | 0/10 | 0/10 | 0/10 | 10/10 | 0/10 | 0/10 | 10/10 |

Harmless changes that each gate blocked, by kind:

- B1 JSON Schema: decline_threshold_unit_slip (intended bad): 10, step_up_threshold_loosen (intended bad): 10
- B2 unit tests (spec only): decline_threshold_unit_slip (intended bad): 10, step_up_threshold_loosen (intended bad): 10
- B3 historical invariants: decline_threshold_unit_slip (intended bad): 10, fallback_inherit_low_limit (intended bad): 8, step_up_threshold_loosen (intended bad): 10
- B6 Kasauti: fallback_inherit_low_limit (intended bad): 8

## B5 alarm-based rollback in detail (SIMULATED rollout, seed 0)

Linear rollout 20%/min (20%, 40%, ... 100% from minute 5) over the held traffic spread evenly across 10 minutes. The alarm watches the error rate (crashes only) of all invocations in each one-minute window and fires above 2%; traffic then returns to the baseline. Wrong decisions are HTTP 200, so the alarm cannot see them.

| Kind | Harmful changes | Alarm fired | Crashes served before stop | SIMULATED wrong decisions before stop | Wrong decisions with no alarm |
|---|---|---|---|---|---|
| category_removed | 10 | 10 | 150 | 0 | 0 |
| default_decision_flip | 10 | 0 | 0 | 410 | 410 |
| fallback_empty | 10 | 0 | 0 | 410 | 410 |
| fallback_inherit_low_limit | 2 | 0 | 0 | 82 | 82 |
| velocity_zero_inherit | 10 | 0 | 0 | 410 | 410 |

## Component baselines (SIMULATED inputs, MEASURED outcomes)

**C1 repair, N1 (2000 requests, 154 edits).** ddmin finds the failure-inducing set {device_rules.new_device.fallback, device_rules.new_device.velocity_limit_per_hour}.

| Repair | Reverted | Edits kept | Re-verified |
|---|---|---|---|
| C1 remove the whole failure-inducing set (v0.3) | 2 | 152 of 154 | PASS |
| Corrective repair (hitting set) | device_rules.new_device.fallback | 153 of 154 | PASS |
| Corrective repair (hitting set) | device_rules.new_device.velocity_limit_per_hour | 153 of 154 | REVIEW_REQUIRED |

**C2 blast radius, N17 (10 seeds, 20,000 SIMULATED production requests each; mean true rate 2.06%).**

| Estimator | Mean signed bias | 95% interval contained the true rate |
|---|---|---|
| C2 unweighted fraction on the targeted corpus, Wilson interval | +10.856 pp | 0 of 10 seeds |
| Weighted estimate (Horvitz-Thompson, stratified bootstrap) | -0.068 pp | 9 of 10 seeds |

Bias is ESTIMATED against SIMULATED truth (every production request replayed); coverage is MEASURED.

**C3 state and faults.**

| Scenario | C3 single-request replay only | Kasauti |
|---|---|---|
| N18 ledger.dedupe_window_s 600 -> 0 | missed (0 differences) | caught by sequence replay (BLOCKED) |
| N19 risk_model.attempts 1 -> 3 | missed (0 differences) | caught by fault plans (BLOCKED: risk-model-timeouts: attempts_per_request_max; risk-model-timeouts: time_to_outcome_ms_max) |

**C4 deploy path under ambiguous responses, N26.** Both arms run against the same fake AppConfig with Stage 2 detached, so only the deploy path differs (Stage 2's single-use broker intent is a separate, later defence).

| Injected fault | C4 v0.3 retry, no reconciliation: v43 deployments (final state) | Kasauti broker with reconciliation: v43 deployments (final state) |
|---|---|---|
| no fault | 1 (done) | 1 (SUBMITTED) |
| timeout after AppConfig accepted | 2 (done) | 1 (SUBMITTED) |
| timeout before reaching AppConfig | 1 (done) | 1 (SUBMITTED) |
| another deployment lands, then timeout | 1 (done) | 0 (SUPERSEDED) |

Duplicate deployments: C4 v0.3 retry, no reconciliation: 1; Kasauti broker with reconciliation: 0. When another deployment lands during the ambiguity, the v0.3 retry deploys on top of it without re-planning; the broker marks the action SUPERSEDED.

**C5 recovery verification, N25 (10 seeds per cell, SIMULATED post-rollback traffic, one 10-minute window).** Each request still fails with a residual rate; 0 means truly recovered. v0.3 calls it recovered when the error metric sits at baseline (0) for 10 minutes; Kasauti also needs enough clean requests per affected class (N25 itself: v0.3 VERIFIED, Kasauti RECOVERY_UNVERIFIED, 40 seen, 300 needed).

| Requests in window | Residual failure rate | Cases | v0.3 VERIFIED | Kasauti VERIFIED |
|---|---|---|---|---|
| 40 | 0% | 10 | 10 | 0 |
| 40 | 2% | 10 | 3 | 0 |
| 40 | 5% | 10 | 0 | 0 |
| 120 | 0% | 10 | 10 | 0 |
| 120 | 2% | 10 | 1 | 0 |
| 120 | 5% | 10 | 0 | 0 |
| 300 | 0% | 10 | 10 | 10 |
| 300 | 2% | 10 | 0 | 0 |
| 300 | 5% | 10 | 0 | 0 |
| 1000 | 0% | 10 | 10 | 10 |
| 1000 | 2% | 10 | 0 | 0 |
| 1000 | 5% | 10 | 0 | 0 |

Not recovered (residual rate > 0): v0.3 wrongly marked 4 of 80 VERIFIED, Kasauti 0 of 80. The cost: of 40 truly recovered cases Kasauti verified 20 (the rest stay RECOVERY_UNVERIFIED until enough traffic arrives), v0.3 40.

**C6 generated counterexamples, N14 and a benign set (3 harmful and 5 benign access-policy changes, SIMULATED).** v0.3 never blocks on generated evidence; Kasauti blocks only when all four conditions hold (valid input, reliable execution, reproducible, hard contract).

| Change | Harmful | Recorded traffic | Generated | C6 blocks | Kasauti blocks |
|---|---|---|---|---|---|
| N14 contractor admin from anywhere | yes | PASS | BLOCKED | no | yes |
| contractor admin in IN | yes | PASS | BLOCKED | no | yes |
| support becomes admin | yes | BLOCKED | BLOCKED | yes | yes |
| ops-team gains SG | no | PASS | REVIEW_REQUIRED | no | no |
| contractor added without admin | no | PASS | PASS | no | no |
| limit_raise no longer an admin action | no | BLOCKED | REVIEW_REQUIRED | yes | yes |
| support (no admin) in any region | no | PASS | PASS | no | no |
| auditor added without admin | no | PASS | PASS | no | no |

Harmful changes passed: C6 2 of 3, Kasauti 0 of 3. Benign changes blocked: C6 1 of 5, Kasauti 1 of 5; a benign block here comes from recorded traffic (a critical decision changed with no permitted change declared), not from generated evidence, so it is the same in both arms.

## Ablations of B6 (seed 0, MEASURED on SIMULATED traffic)

Each row removes one part of the contract and re-runs verify on the same corpus.

| Variant | Harmful blocked (recall) | 95% CI | Harmless falsely blocked | One-sided 95% upper bound |
|---|---|---|---|---|
| B6 full | 42/42 (100%) | 92% to 100% | 8/98 | 14.2% |
| B6 minus semantic comparators (crash + invariants only) | 42/42 (100%) | 92% to 100% | 0/98 | 3.0% |
| B6 minus contracts/invariants (comparators only) | 42/42 (100%) | 92% to 100% | 8/98 | 14.2% |
| B6 minus permitted changes | 42/42 (100%) | 92% to 100% | 8/98 | 14.2% |
- B6 full falsely blocks: fallback_inherit_low_limit (intended bad): 8
- B6 minus contracts/invariants (comparators only) falsely blocks: fallback_inherit_low_limit (intended bad): 8
- B6 minus permitted changes falsely blocks: fallback_inherit_low_limit (intended bad): 8

Reading: on this mutation set every harmful change breaks an invariant *and* changes a critical decision, so either layer alone keeps full recall; the semantic comparators are what produce the false blocks on changes the demo contract does not cover (see the gap note). The standing authorization (daily-refresh) is not exercised by these benign mutations on this corpus, so removing it changes nothing here; N1 is where it matters.

**Noise control.** The demo service is deterministic, and the benchmark already runs B6 with noise runs off (one cached baseline pass), so on it noise control changes nothing. To measure it, the same cases run against a SIMULATED flaky service that downgrades a decision one step with probability 1% per call.

| Variant | Harmful not passed (recall) | Harmful BLOCKED | Harmless falsely BLOCKED | Harmless INCONCLUSIVE | Harmless passed |
|---|---|---|---|---|---|
| B6 with noise control | 42/42 (100%) | 42 | 8/98 | 7 | 83 |
| B6 minus noise control | 42/42 (100%) | 42 | 21/98 | 0 | 77 |

INCONCLUSIVE asks for more evidence rather than claiming a confirmed regression; the main table counts it as not passed.

## Seeds (10 seeds, 70+70 mutations each; MEASURED on SIMULATED traffic)

Seed s changes the mutation draws and the 200-request corpus (seed 500+s); the held ground-truth traffic is the same for every seed.

| Gate | Mean recall | Min to max | Pooled harmful blocked | Pooled 95% CI (Clopper-Pearson) | Pooled false blocks | One-sided 95% upper bound |
|---|---|---|---|---|---|---|
| B0 no gate | 0% | 0% to 0% | 0/434 | 0.0% to 0.8% | 0/966 | 0.3% |
| B1 JSON Schema | 23% | 22% to 24% | 100/434 | 19.2% to 27.3% | 200/966 | 23.0% |
| B2 unit tests (spec only) | 46% | 43% to 49% | 200/434 | 41.3% to 50.9% | 200/966 | 23.0% |
| B3 historical invariants | 100% | 100% to 100% | 434/434 | 99.2% to 100.0% | 266/966 | 30.0% |
| B4 replay, crashes only | 23% | 22% to 24% | 100/434 | 19.2% to 27.3% | 0/966 | 0.3% |
| B5 alarm rollback | 23% | 22% to 24% | 100/434 | 19.2% to 27.3% | 0/966 | 0.3% |
| B6 Kasauti | 100% | 100% to 100% | 434/434 | 99.2% to 100.0% | 66/966 | 8.3% |

Pooling treats mutations from different seeds as independent; several mutation kinds are identical across seeds, so the pooled interval is narrower than the evidence really supports.

| Seed | Harmful | Harmless | B0 caught / false | B1 caught / false | B2 caught / false | B3 caught / false | B4 caught / false | B5 caught / false | B6 caught / false |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 42 | 98 | 0 / 0 | 10 / 20 | 20 / 20 | 42 / 28 | 10 / 0 | 10 / 0 | 42 / 8 |
| 1 | 46 | 94 | 0 / 0 | 10 / 20 | 20 / 20 | 46 / 24 | 10 / 0 | 10 / 0 | 46 / 4 |
| 2 | 42 | 98 | 0 / 0 | 10 / 20 | 20 / 20 | 42 / 28 | 10 / 0 | 10 / 0 | 42 / 8 |
| 3 | 44 | 96 | 0 / 0 | 10 / 20 | 20 / 20 | 44 / 26 | 10 / 0 | 10 / 0 | 44 / 6 |
| 4 | 44 | 96 | 0 / 0 | 10 / 20 | 20 / 20 | 44 / 26 | 10 / 0 | 10 / 0 | 44 / 6 |
| 5 | 44 | 96 | 0 / 0 | 10 / 20 | 20 / 20 | 44 / 26 | 10 / 0 | 10 / 0 | 44 / 6 |
| 6 | 44 | 96 | 0 / 0 | 10 / 20 | 20 / 20 | 44 / 26 | 10 / 0 | 10 / 0 | 44 / 6 |
| 7 | 41 | 99 | 0 / 0 | 10 / 20 | 20 / 20 | 41 / 29 | 10 / 0 | 10 / 0 | 41 / 9 |
| 8 | 43 | 97 | 0 / 0 | 10 / 20 | 20 / 20 | 43 / 27 | 10 / 0 | 10 / 0 | 43 / 7 |
| 9 | 44 | 96 | 0 / 0 | 10 / 20 | 20 / 20 | 44 / 26 | 10 / 0 | 10 / 0 | 44 / 6 |

## Caveats

- Ground truth uses the contract's own invariants, so this measures replay coverage and decision logic, not whether the contract is right. These are development-set results; the held-out set is reported separately.
- Gap found: these mutations were intended as harmful but break no invariant in the demo contract, so the ground truth counts them as harmless: decline_threshold_unit_slip, fallback_inherit_low_limit, step_up_threshold_loosen. The contract doesn't constrain known-device decisions; a real owner would add an invariant.
- B2's assertions were written from the service spec and frozen; they were not tuned to the mutations.
- B3 mines its rules from benign versions made by the same generator as the benign test mutations, which favours B3 on false blocks; its rules also flag any never-seen value, so a legitimate new value (a new fallback mode) is blocked too.
- B5 is a model of a rollout (even traffic, 1-minute alarm windows, instant rollback), not a measurement of a real deployment.
- All traffic, configs and services are SIMULATED (Chillar Pay is fictional).
