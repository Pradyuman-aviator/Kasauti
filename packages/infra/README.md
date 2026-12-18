# packages/infra

The optional replay Lambda pair is enabled with `EnableReplaySandbox=true`.
The `ReplayRunnerName` stack output identifies the runner. Invoke it with a JSON
object containing `source: "SIMULATED"` and a `jobs` array. Each job contains an
allowlisted `handler` (`score_payment` or `price_quote`), a `request`, a versioned
configuration `snapshot`, and optionally its `tape` entries. The response keeps
input order and reports a status per job.

After enabling the replay stack, collect the four isolation checks with
(from `packages/engine`) `python -m kasauti.aws.sandbox_evidence --runner RUNNER_NAME --sandbox STACK-replay-sandbox`.
Use an AWS profile authorized to invoke the runner, describe its VPC and Lambda
configuration, and simulate the sandbox role. The command reports network,
credential handling, process state, and dependency replay separately. IAM policy
decisions are labeled as simulations.

SAM template for the AWS side of Kasauti (design doc §6). Owner: Pradyuman.

## What it creates

| Resource | Job |
|---|---|
| AppConfig app `chillar-pay`, envs `prod` and `staging`, profiles `risk-features` and `pricing`, strategy `lin20-5m` | The configs Kasauti guards |
| `EnforceFunction` + AppConfig extension on `PRE_START_DEPLOYMENT`, associated at the application level | Stage 2: refuses deployments without a valid attestation and broker intent |
| `VerifyStateMachine` (Step Functions Standard) with Verify, Repair and Attest Lambdas | Stage 1 |
| `BrokerFunction` with a Function URL (AWS_IAM) | The only path to `StartDeployment` |
| KMS key `ECC_NIST_P256` (SIGN_VERIFY) | Signs attestations; only the signer role may sign |
| DynamoDB table, S3 evidence bucket | Attestation index, intents, locks, runs |
| `DenyDirectDeployPolicy` | Attach to every human, CI and agent role so only the broker deploys |
| Budget alert (optional email) | Protects the free credits |

## Prerequisites (one time)

1. A team IAM or SSO role authorized for the stack, artifact bucket and Bedrock model.
2. `aws configure`: region **`ap-south-1`**.
3. `aws sts get-caller-identity` must work. The deployment script checks `AWS_CLI`, then `packages/infra/.venv/bin/aws`, then `aws` on PATH.
4. An S3 bucket for deployment artifacts: `aws s3 mb s3://kasauti-artifacts-<your-suffix>`.

## Build and deploy (no SAM CLI or Docker needed)

From the repository root, after `bun install` and `bun run setup`:

```bash
KASAUTI_ARTIFACTS_BUCKET=kasauti-artifacts-<your-suffix> \
KASAUTI_PARAMS="BudgetEmail=<you@example.com>" \
bun run deploy
aws cloudformation describe-stacks --stack-name kasauti --query "Stacks[0].Outputs"
```

`bun run deploy` lints the template, builds the dashboard and the Lambda bundle
(`build.py` copies the engine and `apps/kasauti/out` into `build/`), then runs
`aws cloudformation package` and `deploy`. Optional variables: `AWS_REGION`
(default `ap-south-1`), `KASAUTI_STACK` (default `kasauti`), `KASAUTI_PARAMS`
(space-separated `Key=Value` overrides) and `AWS_CLI` (path to the AWS CLI).
`bun run build` alone produces the bundle without deploying.

## Gate tamper alerts

Two layers watch the gate itself:

- **Push (seconds to minutes):** a single-region CloudTrail trail (`kasauti-gate-trail`, write-only management
  events) feeds an EventBridge rule. `TamperAlertFunction` alerts to the SNS `AlertTopic` on writes to the gate's
  controls: removing or changing an AppConfig extension or its association, redefining or deleting a deployment
  strategy, deleting the guarded app, environment or profile, changing the Stage 2 Enforce function (code,
  configuration, concurrency, permissions) and disabling, scheduling deletion of, or re-policying the signer key.
  Failed attempts alert too, labelled `GATE_TAMPER_ATTEMPT`.
- **Poll (every 5 minutes):** the reconciler checks the association is still in place (`GATE_REMOVED`), so the
  alarm still fires if someone removes the push path first.

Prove it with `AWS_PROFILE=<profile> python -m demo.aws_tamper` from `packages/engine`: it attaches an AWS-owned
extension to a throwaway app, deletes the association, and waits for the alert (it never touches the real gate).

Not covered: IAM is a global service, so its CloudTrail events reach EventBridge only in us-east-1; detaching
`DenyDirectDeployPolicy` is not alerted by this stack. Subscribe an email or chat endpoint to `AlertTopic` to
receive alerts; the stack creates none.

## Known deviations from the design doc (stated honestly)

- Stage 2 fetches the signer public key with `kms:GetPublicKey` at cold start instead of bundling it in a code-signed package (P2: code signing).
- Evidence bucket uses SSE-S3, not SSE-KMS, to keep KMS costs down.
- The conflicting-update guard (`LatestDeploymentNumber`) is not passed yet; the broker's environment lock plus reconciliation by action token prevents duplicate deployments. Confirm the parameter in the #1 sandbox tests.
- The corpus replayed in AWS is SIMULATED demo traffic until the capture layer (#5) is deployed.

## Public site and judge playground

Deploy with a random session secret to enable the public site: one Lambda Function URL serves the built dashboard (`apps/web/dist`) and the playground API at `/api/playground/*` on a single HTTPS origin. (CloudFront isn't used because new AWS accounts must be verified by AWS Support before they can create distributions.)

```bash
SECRET=$(python -c "import secrets;print(secrets.token_urlsafe(40))")
KASAUTI_ARTIFACTS_BUCKET=kasauti-artifacts-<your-suffix> KASAUTI_PARAMS="PlaygroundSecret=$SECRET" bun run deploy
```

The playground signs with its own KMS key, which the real Stage 2 never trusts. It has per-session rate limits, a daily cap and a kill switch (`KASAUTI_PLAYGROUND_DISABLED=1`).

## Optional second review

### Live rollout checklist

Local builds and fake-client tests do not establish account access. From the repository root, use an authenticated team profile to check the target before any inference or deployment. For a WSL terminal with the project-local AWS CLI, use [AWS console sign-in](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) if permitted by the team.

```sh
export PATH="$PWD/packages/infra/.venv/bin:$PATH"
export AWS_PROFILE=kasauti AWS_REGION=ap-south-1
aws login --remote --profile "$AWS_PROFILE" --region "$AWS_REGION"
aws sts get-caller-identity
aws cloudformation describe-stacks --stack-name kasauti --query 'Stacks[].StackStatus'
```

Confirm the artifact bucket and model with the account owner. Check [Bedrock model access](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html) if inference is denied. Test the chosen model on a simulated record with the [CLI walkthrough](../../README.md#try-a-second-review). For deployment, pass `ReviewModel=mistral.ministral-3-3b-instruct ExplainModel=mistral.ministral-3-3b-instruct` in `KASAUTI_PARAMS` alongside any existing overrides. Verify both functions in the deployed workflow before reporting live results.

### Routing and audit

The Stage 1 workflow runs Verify → Review → CheckReview → Explain → Decide. Set the SAM parameter `ReviewModel` to a supported Ministral ID on Bedrock Mantle to enable inference. The default empty value skips inference. Clear it to roll back independently of `ExplainModel`. The local CLI uses `KASAUTI_REVIEW_MODEL` and `AWS_REGION`. Stage 1 uses the regional Bedrock Mantle chat completions endpoint and has no Claude fallback.

Only PASS with a validated escalation routes to NeedsReview instead of automatic attestation. A timeout, rejected answer or missing access leaves the engine verdict in effect, including a PASS. Explain failures cannot undo an escalation. The Review role can read run records and invoke inference. It cannot sign, deploy or write records.

Inspect the execution output and DynamoDB partition `RUN#<run_id>`. META retains the original record and optional explanation. REVIEW contains the applied verdict pair and review JSON when the audit write succeeds. If Explain fails before that write, use workflow history. Newly signed statements include both verdicts in evidence. An escalated execution does not issue a signature.

Test with structured output enabled on the regional endpoint. Confirm a PASS reaches Attest, a validated escalation reaches NeedsReview without signing, and a model outage preserves the engine route. Check latency and token usage. Live tests with simulated traffic do not measure accuracy.
