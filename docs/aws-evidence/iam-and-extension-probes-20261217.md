# AWS probes for issue #1: AppConfig extension, IAM, optimistic concurrency, agent header, DNS-off VPC

- Date: 2026-12-17 (08:05 to 08:20 UTC). Region `ap-south-1`. AWS CLI `aws-cli/2.44.2`.
- Caller: `arn:aws:iam::<account-id>:user/pradyuman` (profile `kasauti`).
- Everything ran in a throwaway stack `kasauti-probe` (template: `probe-template.yaml` in this folder). The live `kasauti` stack and its resources were not read or changed.
- The account ID is masked as `<account-id>`. `554480029851` in the template is the AWS-owned publisher account of the AppConfig Lambda extension layer, not ours.
- Labels: **MEASURED** = seen in this run. **FROM DOCUMENTATION** = not measured.

## Probe set-up

| Resource | ID |
|---|---|
| AppConfig application `kasauti-probe` | `msk8vjb` |
| Environment `probe-env` | `ocbzj4e` |
| Hosted freeform profile `probe-profile`, version 1 = `{"probe": 1}` | `qrd8g2b` |
| Strategy A `kasauti-probe-A` (0 min duration, 0 min bake, 100 %, LINEAR) | `r7trnlh` |
| Strategy B `kasauti-probe-B` (same settings) | `e5swn1c` |
| Extension `kasauti-probe-ext` (PRE_START_DEPLOYMENT, associated at application level, dynamic params `mode`, `token`) | `n0dx9mk` |
| Extension Lambda `kasauti-probe-ext` | python3.12, Lambda timeout 90 s |

The extension Lambda logs the full event, calls `GetDeployment(DeploymentNumber from event)` and `ListDeployments` on itself, then acts on `mode` (dynamic parameter first, else `mode=` in the Description): `echo` returns, `error` raises, `sleep:N` sleeps N s.

```bash
export AWS_PROFILE=kasauti AWS_DEFAULT_REGION=ap-south-1 MSYS_NO_PATHCONV=1 PYTHONUTF8=1
AWS="/c/Program Files/Amazon/AWSCLIV2/aws.exe"
"$AWS" cloudformation deploy --stack-name kasauti-probe --template-file probe-template.yaml --capabilities CAPABILITY_IAM
# every deployment:
"$AWS" appconfig start-deployment --application-id msk8vjb --environment-id ocbzj4e \
  --deployment-strategy-id <A|B> --configuration-profile-id qrd8g2b --configuration-version 1 \
  --description "<desc>" [--dynamic-extension-parameters 'kasauti-probe-ext#mode=<mode>'] [--latest-deployment-number N]
# then poll get-deployment until COMPLETE / ROLLED_BACK / REVERTED
```

Windows note: the CLI fails to print non-ASCII (`'charmap' codec can't encode character '✓'`) unless `PYTHONUTF8=1` is set. This happens only in the local CLI and does not affect the API.

---

## Q1. Fail closed or open? (MEASURED: **fail closed, every time**)

In every failure case `StartDeployment` itself returns an error **synchronously**. No deployment record is created, the deployment number is not used up, and `ListDeployments` afterwards shows no entry for the attempt. No deployment reaches a `ROLLED_BACK` state, because none exists.

| Case | Lambda behaviour | `StartDeployment` result | Wall time | Deployment created? |
|---|---|---|---|---|
| `mode=error` (raise) | ran 356 ms, raised `Exception` | `BadRequestException: Error invoking extension kasauti-probe-ext: Unhandled error, Lambda Request ID: 0b151773-…` | 2-3 s | No |
| `sleep:3` (control) | 3.05 s | success, deployment #2 `COMPLETE` | 6 s | Yes |
| `sleep:5` | 5.04 s | `BadRequestException: Error invoking extension kasauti-probe-ext: Error when calling lambda function arn:aws:lambda:ap-south-1:<account-id>:function:kasauti-probe-ext. Execution did not complete before the extension timeout of 5000 milliseconds.` | 6 s | No |
| `sleep:15` | 15.05 s (kept running after AppConfig gave up) | same 5000 ms timeout error | 7 s | No |
| `sleep:30` | 30 s (kept running) | same 5000 ms timeout error | 7 s | No |
| `sleep:60` | 60 s (kept running) | same 5000 ms timeout error | 7 s | No |
| Reserved concurrency 0 (throttled) | not invoked (no log line) | `InternalServerException when calling the StartDeployment operation (reached max retries: 2):` (empty message). With `AWS_MAX_ATTEMPTS=1`: `(reached max retries: 0)`, 1 s | 1-3 s | No |

Findings:
- **The AppConfig extension timeout is 5000 ms**, fixed, whatever the Lambda's own 90 s timeout is. The error text says so. A Lambda that sleeps exactly 5 s already loses. The Kasauti Stage-2 Lambda must answer well under 5 s, cold start included (this probe's cold start was 449 ms init + 329 ms run).
- A throttled Lambda gives a generic **500 `InternalServerException`** that the CLI/SDK retries (it is retryable). Fail-closed still holds, but a broker must not treat retry exhaustion as "AppConfig down, proceed".
- AppConfig made one invocation per attempt (one `START` per attempt in the logs, with no retries of the Lambda by AppConfig).

Commands: `r-series1.txt`, `r-series2.txt`, `r-throttle.txt`, `r-q5.txt`; Lambda logs in `all-ext-logs.txt`.
```bash
"$AWS" lambda put-function-concurrency --function-name kasauti-probe-ext --reserved-concurrent-executions 0
# start-deployment ... -> InternalServerException
"$AWS" lambda delete-function-concurrency --function-name kasauti-probe-ext
```

## Q2. Do GetDeployment and ListDeployments work inside the extension? (MEASURED: **the calls work, but the in-progress deployment does not exist yet**)

- `GetDeployment` with the event's own `DeploymentNumber` always fails, on every invocation:
  `ResourceNotFoundException: Deployment with Application Id msk8vjb, Environment Id ocbzj4e, and deploymentNumber 1 could not be found for account <account-id>.`
- `ListDeployments` succeeds (IAM and network are fine) and returns only **earlier** deployments, e.g. for #5: `[{4, COMPLETE}, {3, COMPLETE}, {2, COMPLETE}, {1, COMPLETE}]`. The very first call returned `[]`.
- The event's `DeploymentNumber` is **tentative**. Failed or refused attempts reuse the same number: the events show `DeploymentNumber: 2` for three `error` attempts, two `sleep` attempts and then the successful `sleep:3`. The number is only real once `StartDeployment` returns.
- Consequence: the extension must decide only from the event payload (it already carries `Description`, `Parameters`, `Content`, `ContentVersion`, `DeploymentNumber`, `PreviousDeploymentNumber`). It cannot read the deployment back. Note: the event has **no deployment strategy ID**.

Full event keys (MEASURED): `Application{Id,Name}, ConfigurationProfile{Id,Name}, ConfigurationProfileType, Content (base64), ContentType, ContentVersion, DeploymentNumber, Description, Environment{Id,Name}, InvocationId, Parameters, PreviousDeploymentNumber, TriggeredBy ("USER"), Type ("PreStartDeployment")`.

Example event (deployment #1):
```json
{"InvocationId": "xl87xzq", "Parameters": {"mode": "echo", "token": "kasauti-action:abc123"}, "Type": "PreStartDeployment",
 "Application": {"Id": "msk8vjb", "Name": "kasauti-probe"}, "Environment": {"Id": "ocbzj4e", "Name": "probe-env"},
 "ConfigurationProfile": {"Id": "qrd8g2b", "Name": "probe-profile"}, "Content": "eyJwcm9iZSI6IDF9", "ContentType": "application/json",
 "ContentVersion": "1", "DeploymentNumber": 1, "Description": "mode=echo kasauti-action:abc123 résumé ✓ 検証 ★",
 "PreviousDeploymentNumber": 0, "ConfigurationProfileType": "AWS.Freeform", "TriggeredBy": "USER"}
```

## Q3. Do Description and DynamicExtensionParameters arrive unchanged? (MEASURED: **yes, byte for byte, unicode included**)

```bash
"$AWS" appconfig start-deployment ... --description "mode=echo kasauti-action:abc123 résumé ✓ 検証 ★" \
  --dynamic-extension-parameters 'kasauti-probe-ext#token=kasauti-action:abc123,kasauti-probe-ext#mode=echo'
```
- Event `Description`: `"mode=echo kasauti-action:abc123 résumé ✓ 検証 ★"` (identical).
- Event `Parameters`: `{"mode": "echo", "token": "kasauti-action:abc123"}`. The `extension-name#` prefix is stripped.
- `GetDeployment` afterwards: `"Description": "mode=echo kasauti-action:abc123 résumé ✓ 検証 ★"` (identical). `AppliedExtensions[0].Parameters` = `{"mode":"echo","token":"kasauti-action:abc123"}`, so **dynamic parameter values stay readable in GetDeployment** (treat them as non-secret).
- Unicode in a dynamic parameter value (`--cli-input-json '{"DynamicExtensionParameters":{"kasauti-probe-ext#token":"kasauti-action:abc123 ✓ 検証", ...}}'`): it arrived unchanged in the event, and GetDeployment #6 returned it unchanged.
- An undeclared dynamic parameter is refused before anything runs: `BadRequestException: Unable to find a dynamic parameter undeclared within extension kasauti-probe-ext Either the provided parameter is static or the parameter does not exist.`
- The key format is `<extension name>#<param>`. The CLI pattern is `^([^#\n]{1,96})#([^\/#\n]{1,64})$`, the value is at most 2048 characters, and there are at most 10 entries (from `start-deployment help`).

## Q4. Does a role allowed one deploymentstrategy ARN get denied with another? (MEASURED: **yes, denied**)

The role was created in the probe stack, with trust `arn:aws:iam::<account-id>:root`. Policy: `appconfig:StartDeployment` on the application, environment and configurationprofile ARNs and `deploymentstrategy/r7trnlh` only, plus Get/ListDeployments.
```bash
"$AWS" sts assume-role --role-arn arn:aws:iam::<account-id>:role/kasauti-probe-ScopedDeployerRole-KQtk8lM8a5s9 --role-session-name kasauti-probe-q4
# with the temporary credentials:
start-deployment ... --deployment-strategy-id r7trnlh   -> deployment #5 COMPLETE
start-deployment ... --deployment-strategy-id e5swn1c   -> denied
```
`AccessDeniedException: User: arn:aws:sts::<account-id>:assumed-role/kasauti-probe-ScopedDeployerRole-KQtk8lM8a5s9/kasauti-probe-q4 is not authorized to perform: appconfig:StartDeployment on resource: arn:aws:appconfig:ap-south-1:<account-id>:deploymentstrategy/e5swn1c because no identity-based policy allows the appconfig:StartDeployment action`

Control: the admin user started strategy B fine (#4). The IAM denial happens **before** the extension is invoked: no event was logged for `q4-denied-strategyB`.

## Q5. Optimistic concurrency on StartDeployment (MEASURED: **`--latest-deployment-number` exists in CLI 2.44.2; a mismatch gives 409 ConflictException**)

From `aws appconfig start-deployment help`: `[--latest-deployment-number <value>]` (integer). "The number of the latest deployment. Use this value to ensure that the deployment starts from the expected state and to prevent conflicting updates."

| Sent | Actual latest | Result |
|---|---|---|
| 1 | 2 | `ConflictException: The latest deployment number in environment ocbzj4e is 2, which does not match the expected value 1. (Service: AWSAppConfigData; Status Code: 409; Error Code: ConflictException; ...)` |
| 99 | 2 | `ConflictException: ... is 2, which does not match the expected value 99.` |
| 2 | 2 | success, deployment #3 |
| 2 | 3 | `ConflictException: ... is 3, which does not match the expected value 2.` |

**Gotcha (MEASURED):** the PRE_START_DEPLOYMENT extension **is invoked even for requests that then fail the LatestDeploymentNumber check**. Events were logged for `q5-stale`, `q5-future` and `q5-stale2`. The concurrency check runs after the extension, so the extension must not record any side effect as "deployment approved/started". Only a successful `StartDeployment` response counts.

## Q6. AppConfig agent configuration-version header (MEASURED, Lambda extension variant of the agent)

The four AppConfig user-guide pages on the agent and Lambda extension (`appconfig-agent-how-to-use.html`, `appconfig-agent-how-to-use-additional-features.html`, `appconfig-integration-lambda-extensions.html`, `appconfig-integration-lambda-extensions-versions.html`) do **not** document response headers. Only the request header `Entity-Id` is mentioned. So it was measured instead:

A Lambda with layer `arn:aws:lambda:ap-south-1:554480029851:layer:AWS-AppConfig-Extension:322` (the latest x86_64 layer for ap-south-1 per https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-integration-lambda-extensions-versions.html) did `GET http://localhost:2772/applications/kasauti-probe/environments/probe-env/configurations/probe-profile`:
```json
{"status": 200,
 "headers": {"Configuration-Version": "1", "Content-Type": "application/json", "Date": "Thu, 17 Dec 2026 08:18:00 GMT", "Content-Length": "12", "Connection": "close"},
 "body": "{\"probe\": 1}"}
```
The header is **`Configuration-Version`**, and its value is the deployed hosted configuration version number (`1`). This is measured on the Lambda-extension build of the agent. That the EC2/ECS/EKS agent binary returns the same header is **inferred**, not measured.

## Q7. DNS-off VPC + no-egress SG (MEASURED)

Two VPCs with no IGW and no NAT, one private /26 subnet each. The SG egress was replaced by a single rule to `127.0.0.1/32`, so there is effectively no egress. Each VPC had a VPC Lambda that runs `getaddrinfo('example.com')` and 3 s TCP connects.

| | `enableDnsSupport=false` | `enableDnsSupport=true` (control) |
|---|---|---|
| `/etc/resolv.conf` | `nameserver 169.254.100.5` (configured `10.77.0.2`) | `nameserver 169.254.100.5` (configured `10.78.0.2`) |
| `getaddrinfo('example.com')` | **fails**: `OSError(16, 'Device or resource busy')` after **20.05 s** | **resolves** in 0.04 s (`104.20.23.154`, `172.66.147.243`, 2 IPv6) |
| connect `192.0.2.1:443` (TEST-NET-1) | `TimeoutError` at 3.0 s | `TimeoutError` at 3.0 s |
| connect `1.1.1.1:443` | `TimeoutError` at 3.0 s | `TimeoutError` at 3.0 s |

Findings:
- **A no-egress SG does not block DNS.** The control VPC resolved names even with zero SG egress, because traffic to the AWS resolver is not filtered by security groups. Only `enableDnsSupport=false` blocked name resolution.
- A DNS failure costs about 20 s (resolver options `timeout:2 attempts:5`). Set an explicit short timeout in the code under test, or the 20 s stall will eat Lambda time.
- TEST-NET and public connects time out (no RST, no immediate error). Caveat: these VPCs also have no IGW/NAT, so this run cannot tell how much of the connect block comes from the SG and how much from the missing route. Isolating that would need an IGW plus a public IP, which was skipped to stay at no cost.

## Clean-up

```bash
"$AWS" cloudformation delete-stack --stack-name kasauti-probe
"$AWS" cloudformation wait stack-delete-complete --stack-name kasauti-probe
"$AWS" cloudformation describe-stacks --stack-name kasauti-probe   # -> "Stack with id kasauti-probe does not exist"
```
Result (MEASURED): `list-stacks` shows `kasauti-probe DELETE_COMPLETE` (DeletionTime 2026-12-17T08:18:08Z is when the delete was requested; the VPC Lambda ENIs took several more minutes to release). `describe-stacks` returns "does not exist". No leftover AppConfig app named `kasauti-probe`, no `/aws/lambda/kasauti-probe*` log groups, no VPCs tagged `kasauti-probe*`. These probes never touched the `kasauti` stack. It shows `UPDATE_COMPLETE` at 08:17:12Z, but that update was not made by this probe.

## Raw files in this folder
`probe-template.yaml`, `outputs.txt`, `sd-help.txt` (full start-deployment help), `r-echo*.txt/json` (Q3), `r-series1*.txt`, `r-series2.txt`, `r-throttle.txt` (Q1), `r-q3b.txt`, `r-q4.txt`, `r-q5.txt`, `r-q6.txt`, `agent-*.json`, `r-q7.txt`, `net-*.json`, `all-ext-logs.txt` (all extension Lambda log lines, masked).

## What this means for Kasauti

- Stage 2 must answer within AppConfig's fixed 5,000 ms extension timeout. MEASURED: the enforce Lambda's cold start is 318-404 ms init plus about 83 ms per invocation (1,024 MB), so it is far inside the limit. A timeout or error fails closed.
- `Description` arrives unchanged, so Stage 2 binding the broker intent to the action token in `Description` (gate stress suite fix) works in real AWS.
- Known limitation: the extension runs before AppConfig's `LatestDeploymentNumber` check, so a refused or 409-failed request has already been seen by Stage 2. Stage 2 consumes an intent only when the request carries that intent's action token, so an attacker without the token cannot use up the broker's intent.
- The in-progress deployment is not visible to `GetDeployment` inside the extension; Stage 2 decides from the event plus its own DynamoDB state, which is what it already does.
