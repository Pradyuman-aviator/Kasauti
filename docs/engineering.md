# Kasauti engineering guide

[Back to Kasauti](../README.md) · [Architecture](#architecture) · [More demos](#explore-more-demos) · [Deployment](#deploy-on-aws) · [Bedrock](#try-a-second-review)

## Design trade-offs

**When would we use it?** Start with a high-impact decision service where the team can replay representative requests, isolate writes and agree on outcomes that must hold. For a simple display setting with a known range, a validator is usually enough.

| Choice | Why it fits the payment example | Cost or limit |
|---|---|---|
| Replay old and new configurations on identical requests | Exposes silent decision changes even when both responses look healthy. | Repeated runs add latency. Unseen devices, dependency behavior or rare sequences can escape detection. Keep rollout monitoring. |
| Human-owned contracts with independent review | Distinguishes a forbidden approval from an intended policy change. | Teams must maintain rules and staff reviews. Too broad a rule can block routine work. |
| Search for interacting edits and re-test repairs | Lets the engineer preserve 152 changes instead of discarding the refresh. | Search consumes extra runs. The minimum is relative to failures found, and a passing repair may still conflict with business intent. |
| Signed evidence plus a broker and an AppConfig extension | Catches a different version or an uncovered rollout strategy at release time. | Adds AWS permissions, keys and operational dependencies. Missing evidence can delay even an urgent release. A break-glass flow remains planned. |
| Keep model assistance optional | A reviewer can flag a concern before signing. The engine and contract provide the reproducible evidence. | Inference adds cost and latency. Invalid output is discarded. A model cannot approve a blocked candidate. |

### What would adoption require?

1. **Service owner** — supply a replayable handler, baseline, candidate, representative pseudonymized inputs and [contract rules](../packages/engine/demo/chillar_pay/contracts/). Confirm that replay cannot make real payments or writes.
2. **Release engineer** — run in observation mode first by comparing local verdicts with human decisions. Measure replay time, missed cases and false blocks on your own changes before enabling enforcement.
3. **Platform team** — configure the [AWS stack](../packages/infra/README.md), restrict direct deployments and test refusal paths. Retain canaries and business alarms for behavior the corpus missed.

The demo provides a Python integration and an AWS AppConfig deployment path. Integrating another service requires its own handler, capture coverage and rules. Production throughput, operating cost and time saved remain unmeasured.

## Architecture

Kasauti answers two questions. **Stage 1** asks whether the candidate changes behavior in a way the contract permits. **Stage 2** asks whether the deployment about to start matches the signed decision and the broker’s request. The local N1 demo exercises Stage 1. Run `bun run kasauti demo GATE` to explore deployment refusals locally.

### How it works

A *baseline* is the configuration used for comparison. A *candidate* is the proposed replacement. A [contract](../packages/engine/demo/chillar_pay/contracts/) names the behavior to preserve and the changes that require authorization.

```mermaid
flowchart TD
    A[Candidate and baseline] --> B{Static checks}
    B -->|Violation| X[BLOCKED]
    B -->|Continue| C[Replay both versions on the same inputs]
    T[Recorded requests] --> C
    C --> D{Evaluate behavior}
    K[Contract and authorizations] --> D
    D -->|Violation| X
    D -->|Approval needed| R[REVIEW_REQUIRED]
    D -->|Insufficient evidence| I[INCONCLUSIVE]
    D -->|Accepted| P[PASS]
    X -->|Repairable replay failure| F[Propose revised candidate]
    F --> B
```

1. **Capture inputs.** The [recorder](../packages/engine/kasauti/capture/) can save pseudonymized requests, dependency responses and sources of nondeterminism such as time and randomness. The payment demos use simulated traffic.
2. **Replay and compare.** For each live code version, the [verifier](../packages/engine/kasauti/verify/engine.py) runs the baseline twice to detect noise. It runs the candidate once and repeats changed results twice for confirmation. The [comparator](../packages/engine/kasauti/compare/) checks decisions, fees, writes and side effects. The optional AWS [replay runner](../packages/engine/kasauti/aws/replay.py) uses an isolated worker with no network egress for synthetic batches when `EnableReplaySandbox=true`.
3. **Explain the verdict.** In N1, the response status stayed at 200 while a new-device payment went from `DECLINE` to `APPROVE`. The contract forbids that transition for risky payments. The 185 intended `STEP_UP` to `APPROVE` changes raise a separate authorization question.
4. **Test a repair.** The [repair search](../packages/engine/kasauti/repair/) tries subsets of edits and verifies the resulting configurations. Removing either faulty edit prevents the risky interaction, but each single-edit repair still needs review. Removing both gives the passing candidate in the [quickstart](../README.md#run-locally).

### From verdict to AWS rollout

```mermaid
flowchart TD
    V[Verify] --> R[Optional second review]
    R -->|Validated escalation of PASS| H[Require independent review]
    R -->|Otherwise| E[Advisory explanation]
    H --> E
    E --> D{Final verdict}
    D -->|BLOCKED| F[Stop and suggest repair if eligible]
    D -->|REVIEW_REQUIRED| N[Stop for independent review]
    D -->|INCONCLUSIVE| I[Fail closed]
    D -->|PASS| S[Sign attestation with KMS]
    S -->|Separate deployment request| B{Broker checks}
    B -->|Accepted| G{AppConfig pre-start check}
    B -->|Rejected| X[Stop rollout]
    G -->|Rejected| X
    G -->|Accepted| L[Start rollout]
```

The [Step Functions workflow](../packages/infra/template.yaml) calls [Lambda handlers](../packages/engine/kasauti/aws/handlers.py). Second review defaults to off. A validated concern can escalate a pass. Review or explanation errors leave the existing verdict in force. Only `PASS` reaches automatic signing. A workflow that finishes successfully with `BLOCKED` or `REVIEW_REQUIRED` produces no automatic authorization.

| Handoff | What the next component checks |
|---|---|
| Verifier → [signer](../packages/engine/kasauti/attest/) | The [statement](../packages/engine/kasauti/attest/statement.py) binds the exact configuration digest to its environment, baseline, policy, deployment constraints and expiry. KMS signs the envelope. S3 holds evidence and DynamoDB indexes attestations. |
| Deployment request → [broker](../packages/engine/kasauti/broker/broker.py) | The broker checks signed evidence, rollout strategy and deployment lock. It records intent in DynamoDB before requesting deployment. IAM denies direct deployment by the developer role. |
| AppConfig → [Stage 2 extension](../packages/engine/kasauti/enforce/extension.py) | At `PRE_START_DEPLOYMENT`, the extension checks the actual version against the attestation and broker intent. Expired evidence or a different content digest stops rollout. See the [recorded refusals](../README.md#aws-deployment-evidence). |
| Rollout → [reconciliation](../packages/engine/kasauti/reconcile/) | Scheduled checks compare intended, validated, deployed and served versions. They flag mismatches and check whether the gate is still installed. CloudTrail, EventBridge and SNS support tamper alerts. |

### Site, API and evidence

The [Next.js app](../apps/kasauti/) exports static pages. The [bundle builder](../packages/infra/build.py) copies `apps/kasauti/out/` into the public Lambda as `web/`, alongside the Python engine and demos. It packages Python dependencies in a separate layer. The Lambda Function URL serves both static assets and the [playground API](../packages/engine/kasauti/playground/).

| Route | Where the result comes from |
|---|---|
| `/`, `/docs/`, `/dashboard/` | Landing page, developer guide and overview in the [app routes](../apps/kasauti/app/). |
| `/evidence/` | The [exporter](../packages/engine/demo/export_dashboard.py) writes N1, N2 and S6 records to [public/data](../apps/kasauti/public/data/). Select **View JSON** to inspect a run. |
| `/benchmarks/`, `/aws-evidence/` | [Dashboard pages](../apps/kasauti/dashboard/pages/) summarize recorded results. Check the [evidence index](claims.md) for provenance. |
| `/playground/` | Interactive requests use the rate-limited API and a separate signing key. A playground result cannot authorize production deployment. |
| `/verify/` | The [browser verifier](../apps/kasauti/public/verify/README.md) checks the signed envelope, expiry and optional configuration bytes. Download the self-contained HTML for offline use. |

<details>
<summary>Engine module guide and additional scenarios</summary>

Paths below are relative to [packages/engine/kasauti](../packages/engine/kasauti/). These tools support different scenarios. A single N1 run exercises only a subset.

| Area | Modules and responsibilities |
|---|---|
| Inputs | [cli.py](../packages/engine/kasauti/cli.py) selects commands. `io.py` and `paths.py` locate and load artifacts. `configaccess.py` tracks configuration reads. |
| Coverage | `corpus/` selects requests, `generate/` probes for counterexamples, `sequences/` exercises multi-step behavior and `faults/` introduces failures. Try N14 for an unexpected permission or N18 for a duplicate payment. |
| Policy | `rules/` and `policyapi/` express checks. `review/` evaluates second opinions and `explain/` produces summaries. Human adoption is required for drafted rules. See [model limits](#status). |
| Diagnosis | `diff/` identifies edits, `graph/` models dependencies and `refs/` describes compatibility. `blast/` estimates affected traffic from samples. N17 shows how sampling bias changes the estimate. |
| Operations | `rollout/` covers mixed versions and stale caches. `decay/` checks dormant settings after code changes. `investigate/` helps trace incidents and evaluate rollback candidates. Try INCIDENT. |
| Cleanup | In S6, `scope/` evaluates the proposed target set against the authorized budget. `scopeguard/` checks targets at execution time. An empty selector can match the whole inventory. The [recorded guard run](aws-evidence/scope-guard-20261217.md) shows how many actions were allowed. |

</details>

### Stress tests

These results measure simulated traffic against an independent business-rule oracle. A review pauses deployment for a decision.

| Suite | Harmful blocked | Sent to review (harmful) | Harmful missed | Harmless blocked |
|---|---:|---:|---:|---:|
| [10,000 random changes](stress10k.md) | 5,032 | 159 | **3** | 908 of 4,806 |
| [1,000 generated changes](fuzz1000.md) | 506 | 25 | **1** | 75 of 468 |

Of the 4,806 harmless changes, 1,484 went to human review. The [13,000-scenario run](stress10k.md) also included 1,000 malformed inputs and 2,000 deployment checks. It recorded zero crashes and zero incorrect deployment approvals **after three fixes and a rerun on the same seed**. The 1,000-change suite used a fresh seed after those fixes.

More evidence includes [90 hand-written scenarios](stress.md), [106 gate tests](claims.md) and [15 earlier misses](fuzz1000-seed2026-before-probing.md).

## Explore more demos

Run `bun run kasauti demo <ID>` from the repository root.

| Goal | Demo ID |
|---|---|
| Inspect attestation, broker and Stage 2 refusals | `GATE` |
| Compare authorized scope with actual effects | `S6` |
| Generate a counterexample for a new admin role | `N14` |
| Compare biased sampling with a weighted estimate | `N17` |
| Reproduce a duplicate payment or retry amplification | `N18`, `N19` |
| Investigate an incident and verify a rollback | `INCIDENT` |

<details>
<summary>More scenarios and incident reproductions</summary>

- Additional scenarios include `N2 N6 N7 N9 N13 N20 N21 N22 N23 N25 S4 S5 S9 S10 S11`. The `S10` demo runs 400 gate mutations.
- [Simulated outage mechanisms](../packages/engine/demo/chillar_pay/outages/) include `S1 S2 S3 S7 S8 N3 N4 N5 N10 N11`. Each module names its source postmortem.
- [Incident reproductions](incidents.md) cover `I01` through `I18`, including two documented misses and one referral to review.

</details>

## Deploy on AWS

Follow the [infrastructure guide](../packages/infra/README.md) for AWS credentials, permissions and the artifacts bucket. Deployment creates AWS resources and can incur charges. After deploying, run `node scripts/py.mjs -m demo.aws_flow` from `packages/engine` with the appropriate AWS profile. This runs the deployment scenario against AWS and writes records to `docs/aws-evidence/`.

## Status

A passing verdict covers the requests, contracts and tests exercised. Unseen behavior can still fail. All payment traffic and money in the demos are simulated.

Stage 1 uses Ministral 3B through Amazon Bedrock Mantle for second reviews and evidence summaries. Rule drafting remains a separate opt-in CLI command. A person must adopt a rule before it can affect enforcement. An optional second review can send a PASS to a human. The engine retains its original verdict. The reviewer cannot unblock a change, choose a repair or sign anything.

With AWS credentials and Bedrock model access, try `bun run kasauti draft-rules N1 --blind --model <bedrock-model-id>`. The recorded tests used a fake model client.

### Try a second review

Open **Dashboard → Inspect AWS review** to see a recorded staging run. Select **Explore an escalation example** to see the separate simulated PASS escalation. Both views use static data. To review a real local run, use the following commands from `packages/engine` with the AWS extra installed and an accessible Bedrock model in `KASAUTI_REVIEW_MODEL`. The optional `--explain` flag adds a second model call. Both calls can incur charges.

```sh
export KASAUTI_REVIEW_MODEL=mistral.ministral-3-3b-instruct
python -m kasauti.cli demo N2 --json > /tmp/kasauti-run.json
python -m kasauti.cli review /tmp/kasauti-run.json --explain --json > /tmp/kasauti-review.json
```

Open the review JSON in Evidence. Files stay in the browser. Try the [sanitized live staging export](aws-evidence/ministral-stage1-20261218.json). This run forced human review. Citation and number checks cannot validate every natural-language claim. The review’s reference to rate limits was unsupported. Missing model configuration produces an `unavailable` review and exit code 2. The public playground never invokes this reviewer. See [Stage 1 configuration](../packages/infra/README.md#optional-second-review).

<details>
<summary>Implementation status, local tests and AWS coverage</summary>

| Area | Status |
|---|---|
| Behaviour replay, contracts, invariants, verdicts | Implemented, tested locally |
| Corrective repair (N1 keeps 152 of 154, N13 keeps 59 of 60, checked by brute force) | Implemented, tested locally |
| Attestations (in-toto/DSSE, KMS signer, offline verifier) | Implemented. Signed with KMS in AWS |
| Stage 1 Verify as a Step Functions workflow | Implemented. Runs in AWS (ap-south-1) |
| Stage 2 AppConfig extension | Implemented. Refuses unverified deployments in AWS, fails closed |
| Deployment broker (strategy binding, intents, lock, reconciliation) | Implemented. Refuses `AllAtOnce` in AWS. Reconciliation tested locally |
| Scope analysis (dedupe, bulk, wildcard/selector, cascades) and runtime scope guard (S6, N9, N16) | Implemented. The scope guard runs in AWS with KMS-signed scope grants, a transactional budget and conditional writes ([evidence](aws-evidence/scope-guard-20261217.md)). The independent-approver flow for scope is local only |
| Cross-config contracts, incompatibility facts, change-set planner (N6, N7) | Implemented, tested locally |
| Weighted blast radius (N17) | Implemented, tested locally |
| Sequences (N18), fault plans (N19), mixed versions (N20), decay (N21), references (N23) | Implemented, tested locally |
| Generated counterexamples (N14), policy API with independent authorization (N22) | Implemented, tested locally |
| Rule tiers T0-T3 and lifecycle (promotion criteria, T1 override, audited weakening, provisional lapse), attestation gate pinned to the policy digest (`kasauti demo N22`) | Implemented, tested locally. Policy compiler conflict checks are pending |
| Static T0/T1 checks for risk-features and bot-features (S1 BLOCKED before replay) | Implemented, tested locally. Only risk-features has an AppConfig validator in AWS |
| Investigate and rollback (S4, S5, S9, S11, N25) | Implemented, tested locally |
| Outage reproductions, SIMULATED toy scale (S1, S2, S3, S7, S8, N3, N4, N5, N10, N11), replay under every live code version, budget comparator | Implemented, tested locally |
| Replay sandbox (VPC with DNS off and no egress, fork per request) | Implemented. Runs in AWS, 18/18 replays identical to local ([evidence](validation/sandbox-families.md)) |
| Capture layer (wrapper, recorder, clock/uuid/random tape, pseudonymizer, boto3 calls taped via botocore event hooks) | Implemented and tested locally. Replayed AWS calls never reach the network. Raw urllib3 traffic is not taped, and captures are of SIMULATED traffic |
| Gate integrity: IAM deny for non-broker roles, `GATE_REMOVED` check every 5 min and real-time tamper alerts through CloudTrail, EventBridge and SNS | Implemented. MEASURED in AWS |
| Real-incident reproductions I01-I18 ([docs/incidents.md](incidents.md)) | 15 caught (2 partly), I16 sent to review, 2 documented misses |
| Stress suites: 13,000 parallel, 1,000 generated, 90 hand-written, 106 gate attacks | [Stress results](#stress-tests) |
| Evidence dashboard | Static dashboard over real local runs |
| Second review of Stage 1 verdicts | Implemented and tested with a fake model client. A validated concern can escalate PASS to REVIEW_REQUIRED before signing. New stacks default to review off. Live Ministral 3B testing on simulated traffic accepted a PASS review and rejected a BLOCKED review containing an unsupported percentage. |
| Plain-English verdict summary (Ministral on Amazon Bedrock), advisory only | Implemented. Runs in the AWS Step Functions path after Review. It reads only the record, rejects any summary with a number not in the record, and fails soft. It is not used for the verdict, repair or signing. Ministral selects statements from the replay record. Code supplies the headline and next action. Live synthetic PASS and BLOCKED summaries passed validation. |
| Contract-rule drafting (Claude on Bedrock, `kasauti draft-rules N1 [--blind]`) | Implemented, tested locally with a fake model client. Each draft must hold on every replay under known-good versions and is scored on known-bad ones. Passing drafts are PROPOSED T3 rules and a contract snippet. A drafted rule cannot be enforced directly: it blocks only after a person adds it to the contract. No run against the real model yet (model access pending) |
| AWS Config rules, Lambda code signing, break-glass flow, policy compiler conflict checks | Designed, not implemented |

</details>

See the [claims and evidence index](claims.md) for measurement labels and supporting records.
