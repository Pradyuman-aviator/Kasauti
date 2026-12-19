# Claims and evidence

Every claim in the README, dashboard and video appears here with its label and the file or command that backs it. If a claim isn't in this table, we don't make it.

Labels: **MEASURED** (our own runs) · **ESTIMATED** (extrapolated, assumptions stated) · **SIMULATED** (synthetic demo traffic or money) · **RESEARCH-BACKED** (a published source) · **UNVERIFIED** (not yet checked).

## Prevention (local engine, reproducible with one command each)

| Claim | Label | Evidence |
|---|---|---|
| The v43 refresh (154 edits) is BLOCKED: `no-new-risky-approvals` broken on 37 of 2,000 replayed payments, DECLINE -> APPROVE | MEASURED on SIMULATED traffic | `python -m kasauti.cli demo N1`; `tests/integration/test_n1_flagship.py` |
| JSON Schema passes the same v43; every response is HTTP 200 | MEASURED | `bench/harness.py` B1 baseline; N1 replay records |
| Cause found: 2 interacting edits of 154; reverting either clears it | MEASURED | `demo N1` repair output; `tests/integration/test_n1_flagship.py::test_repair_offers_152_pass_then_two_153_for_review` |
| N1 in the public playground showed 9 new risky approvals and 52 step-up changes across 600 requests. Applying the 152-edit repair and verifying again returned PASS. | MEASURED on SIMULATED traffic | [Browser capture](n1-playground.png) for the initial verdict and repair options. [Reproduction steps](../README.md#try-the-product) for the follow-up verification. |
| Corrective repair: reverting both interacting edits keeps 152 of 154 and re-verifies PASS; reverting either one keeps 153 of 154 and goes to a human (REVIEW_REQUIRED) | MEASURED | same |
| Repair guarantee is "minimum among repairs consistent with the failures found", not "optimal" | Design statement | `kasauti/repair/search.py` docstring |
| Pricing unit slip (0.018 -> 1.8) BLOCKED by `fee <= 3% of amount` | MEASURED on SIMULATED traffic | `demo N2` |
| Empty cleanup selector: "Authorized <= 5. Effect 1,100 of 4,306. BLOCKED." | MEASURED on SIMULATED inventory | `demo S6`; `tests/integration/test_scope_and_pricing.py` |
| A new admin role passes recorded replay but a valid generated request BLOCKS it; a precondition-violating control does not | MEASURED | `demo N14`; `tests/integration/test_n14_generated.py` |
| A duplicate callback credits twice with dedupe off; single-request replay sees 0 differences, sequence replay BLOCKS | MEASURED | `demo N18` |
| Two retry layers take attempts per request from 3 to 9 under a timeout fault plan; BLOCKED | MEASURED (generated fault evidence) | `demo N19` |
| Naive targeted fraction overstates the production rate; weighted interval coverage over 10 seeds | MEASURED against SIMULATED truth | `demo N17` (see its printed coverage line for the current number) |
| Mixed old/new versions during rollout break `fee charged == fee quoted`; each version alone is consistent | MEASURED | `demo N20` |
| A kill switch that works on code v17 is BROKEN on v18; activating it is BLOCKED | MEASURED | `demo N21` |
| An expiring certificate and an unsupported API version are BLOCKED; a throttled lookup is INCONCLUSIVE | MEASURED with fixtures | `demo N23` |
| Toy reproductions of 18 public config-change incidents: 15 BLOCKED as expected (2 of them partial catches), I16 sent to a human (REVIEW_REQUIRED), 2 documented misses (I17, I18) that PASS | MEASURED on SIMULATED services and traffic; incident facts RESEARCH-BACKED (postmortem links) | `demo I01`..`demo I18`; `docs/incidents.md`; `tests/integration/test_incident_catalogue.py` |

## Enforcement

| Claim | Label | Evidence |
|---|---|---|
| Only the attested repair gets through; tampered content, forged index entries, staging attestations, changed policy, AllAtOnce and intent-less direct deploys are refused with Kasauti's reason | MEASURED locally with a stand-in AppConfig | `demo GATE`; `tests/integration/test_gate.py` |
| Attestations verify offline with standard tooling | MEASURED | `tests/unit/test_attest.py::test_openssl_verifies_offline` |
| Ambiguous `StartDeployment` responses are reconciled by action token: 0 duplicate deployments in the N26 tests | MEASURED locally | `tests/integration/test_gate.py::test_n26_*` |
| In real AWS AppConfig, a direct deploy of tampered content is refused by Stage 2 (`KasautiRefusal: No attestation for sha256:...` in CloudWatch) and AppConfig fails closed; AppConfig itself shows only `Unhandled error` | MEASURED in AWS (ap-south-1) | `docs/aws-evidence/iam-gate-and-stage2-20261217.md`, run files |
| In real AWS, a developer role with `DenyDirectDeployPolicy` gets `AccessDeniedException` (explicit deny) on a direct `StartDeployment`; an account administrator is not bound by it, so Stage 2 is the backstop | MEASURED in AWS | `docs/aws-evidence/iam-gate-and-stage2-20261217.md` |
| The reconciler checks every 5 minutes that the extension is still associated and alerts `GATE_REMOVED` if not | MEASURED in AWS (present case); removal case MEASURED locally only | same; `tests/unit/test_gate_check.py` |
| In real AWS, the broker refuses `AllAtOnce` for an attestation bound to the linear strategy | MEASURED in AWS | `docs/aws-evidence/run-20261217-122311.json` to `-122836.json`; in later runs (`-125626` and `-135848`) the broker refused earlier, with "environment changed since verification" |
| In real AWS: baseline v13 verified in Step Functions, KMS-signed, deployed through the broker and accepted by Stage 2 (deployment 1 COMPLETE) | MEASURED in AWS (ap-south-1) | `docs/aws-evidence/run-20261217-124159.json` |
| In real AWS: the generator's 154-edit v43 is BLOCKED against the live baseline, with the 153-of-154 repair | MEASURED in AWS on SIMULATED traffic | `docs/aws-evidence/run-20261217-125626.json` |
| In real AWS: the repaired version passes, is signed, deployed through the broker, accepted by Stage 2 (deployment 2 COMPLETE) | MEASURED in AWS | same |
| In real AWS, the runtime scope guard is the only role that can change the inventory: the job role's direct write gets `AccessDeniedException`; with the empty (all-SELECTED) plan, 0 of 149 cancellations execute; the verified plan executes its 9 remaining targets; a re-enabled target is skipped, a new match refused, a second run stops at the shared 12-target budget (2 of 5), a revoked grant refused | MEASURED in AWS on a SIMULATED inventory | `docs/aws-evidence/scope-guard-20261217.md`; `tests/unit/test_scope_guard_aws.py` |
| Stage 1 ran Review and Explain with Ministral 3B in ap-south-1. Both returned ok. Forced human review preserved REVIEW_REQUIRED and issued no attestation. | MEASURED in AWS on 60 SIMULATED requests. This did not test a model-initiated escalation. The model mentioned rate limits without support. | [Sanitized workflow export](aws-evidence/ministral-stage1-20261218.json) |
| Only a validated second review can escalate an engine PASS to human review in the optional Review step. Other verdicts and repairs stand. | MEASURED locally with a fake model client. Live Ministral 3B smoke checks used SIMULATED data. No accuracy estimate. | [Review tests](../packages/engine/tests/unit/test_review.py) and [routing definition](../packages/infra/template.yaml) |
| The LLM summary step cannot change a verdict: with the model unavailable, Step Functions run `run_41877a4be05a` (v20) still returned BLOCKED with its repair, and the summary status was `unavailable` | MEASURED in AWS | Step Functions execution output; `tests/unit/test_explain.py` |
| A summary with a number not in the record is rejected (shown as no summary) | MEASURED locally with a fake model client | `tests/unit/test_explain.py` |
| Drafted contract rules are checked by replay: one violated by known-good behaviour, one about data the record lacks, and one that is code are each rejected; the real N1 invariant passes and catches v43 requests | MEASURED locally (N1, 400 requests, SIMULATED traffic); drafts came from a fake model client | `tests/unit/test_draft_check.py`, `tests/unit/test_drafter.py` |
| A model-drafted rule cannot be ENFORCED in any tier, even with hand-set confidence | MEASURED locally | `tests/unit/test_rule_lifecycle.py` |

## Benchmark (development set)

| Claim | Label | Evidence |
|---|---|---|
| Kasauti blocks 42/42 harmful mutations (95% CI 92-100%) vs JSON Schema 10/42 and crash-only replay 10/42 | MEASURED, seed 0, SIMULATED traffic | `docs/bench.md`, `python -m bench.harness 70` |
| Zero blocks on mutations built as benign; 8 blocks on mutations built as harmful that the demo contract's invariants don't cover | MEASURED | `docs/bench.md` "Harmless changes that each gate blocked" |
| Spec-only unit tests block 20/42, mined historical invariants 42/42 with 28/98 false blocks, alarm-based rollback 10/42 (crashes only); 1312 SIMULATED wrong decisions served with no gate vs 0 with Kasauti | MEASURED (rollout SIMULATED), seed 0 | `docs/bench.md` main table and B5 section |
| Over 10 seeds Kasauti blocks 434/434 harmful mutations (pooled CI 99.2-100%), 66/966 false blocks (seed 0: all 8 on mutations built as harmful that the contract does not cover) | MEASURED, SIMULATED traffic | `docs/bench.md` "Seeds" |
| Corrective repair keeps 153 of 154 edits vs 152 when removing the whole failure-inducing set (C1, measured before `19231e6`; since then the 153 options go to a human and 152 is the option that passes); single-request replay misses N18 and N19 (C3) | MEASURED | `docs/bench.md` "Component baselines" |
| Blind retry on timeout (C4) makes 1 duplicate deployment across 4 injected faults, broker reconciliation 0; "metric at baseline for 10 min" (C5) marks 4/80 unrecovered cases VERIFIED, Kasauti 0/80 (verifies 20/40 recovered ones); never blocking on generated evidence (C6) passes 2/3 harmful access-policy changes, Kasauti 0/3, same benign blocks (1/5) | MEASURED on SIMULATED inputs | `docs/bench.md` "Component baselines" |
| Held-out results | Not yet produced | `bench/heldout/` after the Sat 12:00 rules freeze |

## Claims we do not make

"first", "only", "novel"; "proves the change is safe"; "prevented ₹X"; "zero false positives"; "optimal repair"; "exhaustive verification"; "safe in production"; "replaces AppConfig / Ops Agent / LaunchDarkly". All money and payment figures are SIMULATED.

## Stress suites

| Claim | Label | Evidence |
|---|---|---|
| On 13,000 parallel scenarios (seed 1000003, rerun after fixing the 3 bugs the first run found): 3 of 5,194 harmful config changes missed, 908 of 4,806 harmless wrongly blocked and 1,484 sent to a human (after `19231e6`, which sends unread changes to a human; before: 5 missed, 519 to a human), 0 of 2,000 gate attacks wrongly allowed, 0 engine crashes | MEASURED, SIMULATED traffic, independent oracle; same seed before and after fixes | `docs/stress10k.md`, `python -m bench.stress10k` |
| On 1,000 generated scenarios made after all fixes (seed 4242), Kasauti stops 531 of 532 harmful changes (1 missed), wrongly blocks 75 of 468 harmless ones, and never crashes | MEASURED, SIMULATED traffic, independent oracle | `docs/fuzz1000.md`, `python -m bench.fuzz1000 --seed 4242` |
| A test `DeleteExtensionAssociation` raised a `GATE_TAMPER` alert 31 s after the call (second run; the first, 2 min after the trail was created, produced none) | MEASURED in AWS | `docs/aws-evidence/tamper-alert-20261217.md`, `python -m demo.aws_tamper` |
| 106 of 106 gate attacks handled (0 wrong ALLOW, 0 crashes) after 6 fixes; before them 5 wrong ALLOWs and 25 crashes | MEASURED locally | `bench/stress_gate.py`, `tests/integration/test_stress_gate.py` |
| 90 hand-written stress scenarios: 0 misses and 0 engine crashes after fixes (8 crashes and 9 misses before) | MEASURED; development set | `docs/stress.md`, `tests/integration/test_engine_hardening.py` |

