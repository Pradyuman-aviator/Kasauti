# Kasauti (कसौटी)

**Kasauti tests what a configuration change will *do* before it reaches production, proposes the smallest correction when it fails, signs the evidence, and refuses AWS AppConfig deployments that lack it.**

A *kasauti* is the touchstone used to test gold. Built for WeMakeDevs Winter Hacks (17–20 Dec 2026) on AWS.

**Try it live (real engine on AWS Lambda, SIMULATED traffic):** https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/  
Playground API: `https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/api/playground/presets`. Rate limited; signs with a separate playground key that the real gate never trusts.

## The problem in one example (SIMULATED)

A generator (standing in for an AI agent) pushes Chillar Pay's daily `risk-features` refresh: **154 edits**, all plausible. JSON Schema passes. No exception. Every response is HTTP 200.

Two of the edits interact: `velocity_limit_per_hour: 6 → 0` (the code reads 0 as "no limit") and `fallback: step_up → inherit` (the merchant default is APPROVE). Together they **approve risky payments from brand-new devices**. Each edit alone is harmless or already authorized.

```
$ bun run kasauti demo N1
== N1 silent approval: risk-features v42 -> v43 (SIMULATED traffic): BLOCKED
  [BLOCKED] contract no-new-risky-approvals violated on 37 of 2000 recorded requests
  [BLOCKED] $.decision DECLINE -> APPROVE: 37 of 2000 replayed. critical-field change that is not permitted
== Corrective repair
  cause: 2 interacting edit(s): device_rules.new_device.fallback, device_rules.new_device.velocity_limit_per_hour
  repair 1: revert ...fallback, ...velocity_limit_per_hour -> kept 152 of 154, re-verified: PASS
  repair 2: revert ...fallback -> kept 153 of 154, re-verified: REVIEW_REQUIRED
      [REVIEW_REQUIRED] IA-12 permits this change only for edits to categories.*...; this change also edits ...velocity_limit_per_hour
  repair 3: revert ...velocity_limit_per_hour -> kept 153 of 154, re-verified: REVIEW_REQUIRED
  guarantee: minimum among repairs consistent with the failures found
```

Then the repaired version is signed with KMS, deployed through the broker, and **AppConfig refuses anything that wasn't verified**: a one-byte tamper, a staging attestation used for prod, an `AllAtOnce` rollout the attestation didn't cover, or a direct `StartDeployment` that skips the broker.

## Proven on real AWS (ap-south-1)

The same story, end to end, against real AppConfig, Step Functions, KMS and Lambda ([evidence](docs/aws-evidence/)):

1. Baseline v13: verified in Step Functions → signed by KMS → deployed through the broker → accepted by the Stage 2 extension → **COMPLETE**.
2. The generator's 154-edit v43: **BLOCKED** against the live baseline; repair keeps **153 of 154**.
3. The repaired version: **PASS** → signed → broker → Stage 2 → **COMPLETE**.

   *Steps 2-3 ran on 16-17 Dec with the repair that kept 153 of 154 edits. Since the held-out fixes (`19231e6`), that option goes to a human: the undeclared velocity edit is outside IA-12. The repair that passes without a human now keeps 152 of 154. The AWS run has not been repeated with it.*
4. A tampered version deployed directly by an admin: **refused** by Stage 2 (`No attestation for sha256:...` in CloudWatch; AppConfig shows `Unhandled error` and fails closed).
5. The attested version with `AllAtOnce`: **refused** by the broker.
6. A developer role trying the same direct deploy: **AccessDenied** by IAM before AppConfig is even reached.
7. The reconciler checks every 5 minutes that the gate is still attached (`GATE_PRESENT`) and alerts if it is removed; a CloudTrail-driven alert fires within about a minute when anyone changes the gate's extension, Lambda, signing key or strategies.
8. Runtime scope guard: the cleanup job can't write the inventory (`AccessDenied`). When the Cloudflare-shaped empty plan reaches it anyway, **0 of 149** cancellations go through. The verified plan cancels exactly its 9 remaining targets; a re-enabled target is skipped, a new match is refused, a second run stops at the shared budget, and a revoked grant is refused ([evidence](docs/aws-evidence/scope-guard-20261217.md)).

Details: [docs/aws-evidence/iam-gate-and-stage2-20261217.md](docs/aws-evidence/iam-gate-and-stage2-20261217.md).

## Stress tested (MEASURED on SIMULATED traffic)

Ground truth comes from an independent business-rule oracle on different, larger traffic, not from Kasauti's own contracts. Misses and false blocks are listed in each report.

| Suite | Result |
|---|---|
| [13,000-scenario parallel run](docs/stress10k.md): 10,000 random config changes, 1,000 garbage-JSON configs, 2,000 randomized gate attacks (rerun after the 3 bugs its first run found were fixed) | 5,191 of 5,194 harmful stopped (159 of them by sending to a human), **3 missed**; of 4,806 harmless, 908 wrongly blocked (deliberate policy, broken down in the report) and 1,484 sent to a human, mostly settings no replayed request reads (since `19231e6`; before it: 5 missed, 519 sent to a human); gate **2,000/2,000, 0 wrong ALLOW**; **0 engine crashes** |
| [1,000 generated scenarios](docs/fuzz1000.md) (seed 4242, made after every fix, never used for tuning) | 531 of 532 harmful stopped (506 blocked, 25 to review), **1 missed**; 75 of 468 harmless wrongly blocked; **0 engine crashes** |
| [90 hand-written scenarios](docs/stress.md): behaviour, malformed configs, engine edge cases | 47/47 harmful blocked, 0 crashes, 15/15 engine cases as specified (development set: these drove the fixes) |
| 106 attacks on the gate (`python -m bench.stress_gate`): forged/tampered signatures, statement binding, intent replay and races, storage, AWS errors | 106/106: 0 wrong ALLOW, 0 crashes |
| Earlier 1,000 (seed 2026), before neighbourhood probing | 15 missed: [kept as found](docs/fuzz1000-seed2026-before-probing.md) |

The stress suites found 13 engine and 30 gate failure paths (crashes, wrong allows, misses), all fixed with regression tests. The main cost is false blocks (16%), mostly from deliberate policy: any undeclared price change needs an intent, and tightening more than 5% of a request class needs an authorization.

## How it works

```
 change ─▶ Stage 1 VERIFY (Step Functions)
             replay recorded requests under the old and new config, under every live code version
             compare decisions, fees, writes and side effects against human-owned contracts
             sequences · fault plans · mixed versions · generated counterexamples · scope · references
             BLOCKED ─▶ corrective repair (conflicts + minimum-weight hitting set, each option fully re-verified)
             PASS ─▶ ATTEST: in-toto statement in a DSSE envelope, signed by KMS (ECDSA P-256)
 deploy ─▶ BROKER (IAM denies StartDeployment to every other role): attestation, strategy, lock, action states
        ─▶ Stage 2 ENFORCE: AppConfig PRE_START_DEPLOYMENT extension re-checks the attestation and the broker intent
 incident ─▶ INVESTIGATE: replay matrix ─▶ verdict ─▶ replay-proven rollback target ─▶ recovery verified with enough traffic
```

## Status (honest; nothing is "Implemented" without a test or AWS evidence)

| Area | Status |
|---|---|
| Behaviour replay, contracts, invariants, verdicts | Implemented, tested locally |
| Corrective repair (N1: 152 of 154 passes, the two 153-of-154 options go to a human; N13 keeps 59 of 60, checked by brute force) | Implemented, tested locally |
| Attestations (in-toto/DSSE, KMS signer, offline verifier) | Implemented; signed with KMS in AWS |
| Stage 1 Verify as a Step Functions workflow | Implemented; runs in AWS (ap-south-1) |
| Stage 2 AppConfig extension | Implemented; refuses unverified deployments in AWS, fails closed |
| Deployment broker (strategy binding, intents, lock, reconciliation) | Implemented; refuses `AllAtOnce` in AWS; reconciliation tested locally |
| Scope analysis (dedupe, bulk, wildcard/selector, cascades) and runtime scope guard (S6, N9, N16) | Implemented; the scope guard runs in AWS with KMS-signed scope grants, a transactional budget and conditional writes ([evidence](docs/aws-evidence/scope-guard-20261217.md)). The independent-approver flow for scope is local only |
| Cross-config contracts, incompatibility facts, change-set planner (N6, N7) | Implemented, tested locally |
| Weighted blast radius (N17) | Implemented, tested locally |
| Sequences (N18), fault plans (N19), mixed versions (N20), decay (N21), references (N23) | Implemented, tested locally |
| Generated counterexamples (N14), policy API with independent authorization (N22) | Implemented, tested locally |
| Rule tiers T0-T3 and lifecycle (promotion criteria, T1 override, audited weakening, provisional lapse), attestation gate pinned to the policy digest (`kasauti demo N22`) | Implemented, tested locally; policy compiler conflict checks not yet |
| Static T0/T1 checks for risk-features and bot-features (S1 BLOCKED before replay) | Implemented, tested locally; only risk-features has an AppConfig validator in AWS |
| Investigate and rollback (S4, S5, S9, S11, N25) | Implemented, tested locally |
| Outage reproductions, SIMULATED toy scale (S1, S2, S3, S7, S8, N3, N4, N5, N10, N11), replay under every live code version, budget comparator | Implemented, tested locally |
| Replay sandbox (VPC with DNS off and no egress, fork per request) | Implemented; runs in AWS, 18/18 replays identical to local ([evidence](docs/validation/sandbox-families.md)) |
| Capture layer (wrapper, recorder, clock/uuid/random tape, pseudonymizer, boto3 calls taped via botocore event hooks) | Implemented and tested locally; replayed AWS calls never reach the network. Raw urllib3 traffic is not taped, and captures are of SIMULATED traffic |
| Gate integrity: IAM deny for non-broker roles, `GATE_REMOVED` alert every 5 min, real-time tamper alerts (CloudTrail → EventBridge → SNS) on the extension, Enforce Lambda, signer key and strategies | Implemented; MEASURED in AWS: a test `DeleteExtensionAssociation` alerted in 31 s ([evidence](docs/aws-evidence/tamper-alert-20261217.md)). IAM changes are not covered (global events arrive only in us-east-1) |
| Real-incident reproductions I01-I18 ([docs/incidents.md](docs/incidents.md)) | 15 caught (2 partly), I16 now sent to a human, 2 documented misses |
| Stress suites: 13,000 parallel, 1,000 generated, 90 hand-written, 106 gate attacks | See "Stress tested" above |
| Evidence dashboard | Static dashboard over real local runs |
| Plain-English verdict summary (Claude on Amazon Bedrock), advisory only | Implemented; runs in the AWS Step Functions path after Verify. It reads only the record, rejects any summary with a number not in the record, and fails soft. It is not used for the verdict, repair or signing. Model access is not yet enabled on the team account, so the step currently returns `unavailable` and the verdict is unchanged |
| Contract-rule drafting (Claude on Bedrock, `kasauti draft-rules N1 [--blind]`) | Implemented, tested locally with a fake model client. Each draft must hold on every replay under known-good versions and is scored on known-bad ones. Passing drafts are PROPOSED T3 rules and a contract snippet. A drafted rule cannot be enforced directly: it blocks only after a person adds it to the contract. No run against the real model yet (model access pending) |
| AWS Config rules, Lambda code signing, break-glass flow, policy compiler conflict checks | Designed, not implemented |
| Everything else in the design doc | Designed, not implemented |

Every claim and its evidence: [docs/claims.md](docs/claims.md).

## Benchmark (development set, SIMULATED traffic)

From [docs/bench.md](docs/bench.md) (`python -m bench.harness`, seed 0; 10 seeds, ablations and component baselines in the file). 140 mutations of the risk-features config; ground truth replays a separate 3,000-request set.

| Gate | Harmful changes blocked | 95% CI | Harmless changes blocked | SIMULATED wrong decisions served |
|---|---|---|---|---|
| No gate | 0/42 | 0-8% | 0/98 | 1312 |
| JSON Schema | 10/42 | 12-39% | 20/98 | 902 |
| Unit tests written from the spec | 20/42 | 32-64% | 20/98 | 902 |
| Historical invariants (mined) | 42/42 | 92-100% | 28/98 | 0 |
| Replay, crashes only | 10/42 | 12-39% | 0/98 | 1312 |
| Alarm-based rollback (20%/min, 2% error alarm) | 10/42 | 12-39% | 0/98 | 1312 |
| **Kasauti** | **42/42** | **92-100%** | **8/98** | **0** |

Over 10 seeds Kasauti blocks 434/434 harmful mutations (pooled 95% CI 99.2-100%). The alarm never fires on HTTP-200 wrong decisions, so it stops only crashes.

All 8 "harmless" changes Kasauti blocked are mutations we built as harmful that the demo contract's invariants don't cover; zero blocks on changes built as benign. **Held-out (MEASURED, [docs/heldout.md](docs/heldout.md)):** 30 cases written after the rules were frozen, by a fresh Gemini chat that saw only a description of the service; labels are Gemini's, unedited. 8 of 15 harmful changes blocked, 4 sent to a human, 3 passed; 3 of 15 harmless changes blocked. The engine was changed afterwards so that changes replay cannot see go to a human instead of passing ([docs/heldout-followup.md](docs/heldout-followup.md)); those re-scored numbers are not held-out.

**Blast radius honesty (N17, 10 seeds):** the naive "changed / replayed" fraction from a targeted corpus is off by **+10.9 percentage points** on average; the weighted estimate from the estimation sample is off by **−0.07 pp**, and its 95% interval contained the true rate in 9 of 10 seeds.

## Try it

Needs [bun](https://bun.sh) 1.4+ and Python 3.10+. From a fresh clone:

```bash
bun install           # JS deps for every workspace
bun run setup         # Python venv in packages/engine/.venv + engine install (once)
bun run check         # ruff, pytest, tsc, vitest, cfn-lint (Turborepo, cached)
bun run dev           # dashboard at http://localhost:5173
bun run build         # dashboard build + Lambda bundle
bun run data          # regenerate the dashboard's N1/N2/S6 records from real engine runs
```

Run the engine demos with `bun run kasauti <args>`:

```bash
bun run kasauti demo N1       # the flagship: block + corrective repair
bun run kasauti demo GATE     # attestation, broker and Stage 2 refusals
bun run kasauti demo S6       # "Authorized <= 5. Effect 1,100 of 4,306. BLOCKED."
bun run kasauti demo N14      # a generated counterexample blocks a new admin role
bun run kasauti demo N18      # a duplicate payment only a sequence can see
bun run kasauti demo N19      # retry amplification under a fault plan
bun run kasauti demo N17      # biased sampling vs weighted estimate
bun run kasauti demo INCIDENT # investigation, replay-proven rollback, second push blocked
bun run kasauti draft-rules N1 --blind --model <bedrock-model-id>  # needs AWS credentials and Bedrock model access
```

Other scenarios: `N2 N6 N7 N9 N13 N20 N21 N23 N25 S4 S5 S9 S10 S11` (`S10` is the 400-mutation gate fuzz, about 80 s). Real outage mechanisms at toy scale (SIMULATED, source postmortem named in each module under `packages/engine/demo/chillar_pay/outages/`): `S1 S2 S3 S7 S8 N3 N4 N5 N10 N11`. Incident catalogue (SIMULATED, 18 public config-change postmortems, including 2 documented misses and one sent to a human): `I01`-`I18`, table in [`docs/incidents.md`](docs/incidents.md).

**On AWS:** [`packages/infra/README.md`](packages/infra/README.md) deploys the stack (AppConfig, Step Functions, KMS, the broker and the Stage 2 extension) with `KASAUTI_ARTIFACTS_BUCKET=<bucket> bun run deploy`. From `packages/engine`, `AWS_PROFILE=<profile> .venv/Scripts/python -m demo.aws_flow` (`.venv/bin/python` on macOS/Linux) runs the flagship against real AWS and writes evidence to `docs/aws-evidence/`.

## AWS services, by job

| Service | Job |
|---|---|
| AWS AppConfig | Hosted config versions, deployment strategies, and the `PRE_START_DEPLOYMENT` extension that is Stage 2 |
| AWS Step Functions | Stage 1 Verify: verify → repair or attest |
| AWS Lambda | Verify, repair, attest, broker (Function URL, IAM auth), Stage 2 extension |
| AWS KMS | ECDSA P-256 key that signs attestations; only the signer role may sign |
| Amazon DynamoDB | Attestation index, deployment intents, locks, runs |
| Amazon S3 | Evidence bucket and deployment artifacts |
| AWS IAM | Only the broker may deploy, and only with allowed strategies; deny policy for every other role |

## What it is not

Not an AI on-call agent, and no LLM makes a decision. Claude on Bedrock is used in two advisory places: summarising a verdict, and drafting candidate contract rules that replay checks and a person adopts. Not a safety guarantee: a verdict is evidence about the requests, contracts and tests that were run. Repairs are "minimum among repairs consistent with the failures found", not proven optimal. All payment traffic and money in the demo is SIMULATED.

## Layout and contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The full design is in the design doc (v0.4).

```
apps/web/              evidence dashboard (Vite + React); public/ holds the playground, verifier and data
packages/engine/       Python engine: kasauti/ (compare, diff, repair, verify, attest, enforce, broker, ...),
                       demo/ (Chillar Pay, scenarios, AWS flow), bench/, tests/, tools/
packages/infra/        CloudFormation template, Lambda bundle build, deploy script
docs/                  claims, benchmark, AWS evidence
turbo.json             task graph: setup, dev, data, lint, test, build, deploy
```

## AI tools used

Claude Code (Anthropic) and OpenAI Codex were used for planning, coding and review. The full list is in the submission writeup.
