# IAM deny, gate integrity and Stage 2 refusals (real AWS, ap-south-1, 17 Dec 2026)

MEASURED in AWS. Account ID masked as `<account-id>`.

## 1. A developer role cannot deploy directly (IAM explicit deny)

`DeveloperRole` (template) may read and write AppConfig, but has `DenyDirectDeployPolicy` attached.
Assumed it and tried a direct `StartDeployment` to prod:

```
$ aws sts get-caller-identity
arn:aws:sts::<account-id>:assumed-role/kasauti-DeveloperRole-nxAT4eEzQEoK/dev-demo
$ aws appconfig list-hosted-configuration-versions ... --max-results 1
19                                   # reads work
$ aws appconfig start-deployment --application-id s6wt1f7 --environment-id q2rcem4 \
    --configuration-profile-id ctmavn0 --configuration-version 1 --deployment-strategy-id duq6rd3
An error occurred (AccessDeniedException) when calling the StartDeployment operation:
User: arn:aws:sts::<account-id>:assumed-role/kasauti-DeveloperRole-nxAT4eEzQEoK/dev-demo is not authorized
to perform: appconfig:StartDeployment on resource: arn:aws:appconfig:ap-south-1:<account-id>:application/s6wt1f7
with an explicit deny in an identity-based policy: arn:aws:iam::<account-id>:policy/kasauti-DenyDirectDeployPolicy-...
```

The same policy also denies deleting or changing the extension, its association and deployment strategies.
**Limit:** the deny binds only principals it is attached to. The account administrator used for the
end-to-end runs is not bound by it, which is why those runs could attempt a direct deploy at all. For
such principals the Stage 2 extension is the backstop (section 3), and the gate check (section 2)
detects removal of the extension.

## 2. Gate integrity check (reconciler, every 5 minutes)

The reconciler checks that the Kasauti extension is still associated with the application and
publishes `GATE_REMOVED` to the `AlertTopic` SNS topic if not. Live invocation:

```
$ aws lambda invoke --function-name <ReconcileFunction> ...
gate: {'state': 'GATE_PRESENT'}  alerts: 0
```

The removal path (`GATE_REMOVED`) is covered by `tests/unit/test_gate_check.py`. It was not triggered
in AWS, because deleting the association by hand would put the stack out of sync with CloudFormation.

## 3. What "Unhandled error" in AppConfig means

When Stage 2 refuses, the extension Lambda raises `KasautiRefusal`; AppConfig rolls the deployment
back and reports every extension exception as `Error invoking extension kasauti-enforce: Unhandled error`.
The reason is in the enforce Lambda's CloudWatch log (excerpt):

```
[ERROR] KasautiRefusal: Kasauti: BLOCKED. No attestation for sha256:19e6144a... (ctmavn0 v19) in env q2rcem4. Run: kasauti verify
  File "/var/task/kasauti/enforce/extension.py", line 66, in enforce
[ERROR] KasautiRefusal: Kasauti: strategy duq6rd3 not allowed in prod
```

Earlier in the day the log also shows a real bug, fixed before the final runs:
`ClientError ... Attribute name is a reserved keyword; reserved keyword: consumed` (fixed with an
`ExpressionAttributeNames` placeholder in `kasauti/enforce/aws_deps.py`). It also failed closed.
