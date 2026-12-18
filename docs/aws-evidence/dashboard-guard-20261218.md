# Dashboard rollout and CloudFormation Guard review

Your template has 19 violations under the selected AWS rules, counted by distinct failing rule. The prior stack and the proposed release failed the same 19 rules. The dashboard update added no failing rules. This is a template scan, not an account-wide security assessment.

## Deployment checks

- Live Chromium checks passed for dashboard navigation, deep-link reload, keyboard tabs, the coverage warning and the 375-pixel layout. The downloaded JSON matched the curated fixture byte for byte. No API or inference requests were observed during these checks.

- On 18 December 2026 the kasauti stack in ap-south-1 reached `UPDATE_COMPLETE` for change set `kasauti-review-ui-1797594747`. CloudFormation listed one in-place change to `PlaygroundFunction` and no validation errors. Only the web files changed inside the function bundle. All 209 backend files matched the previous artifact.
- The project template passed cfn-lint. Guard 3.4.0 used [AWS rule registry revision 7f7340c](https://github.com/aws-cloudformation/aws-guard-rules-registry/tree/7f7340c26ae5d5e8874651dbffeb12e0e9f505b6/rules/aws). Guard could not parse the original SAM YAML directly. The equivalent cfn-lint JSON representation had 19 failed, 38 passed and 156 skipped rules. Both packaged templates were also checked directly.
- Full local reports are in the ignored `packages/infra/.venv/guard/` directory under `report.json`, `baseline.json` and `release.json`. Treat those files as private. The deployment retained all stack parameters, role policies, model settings and data stores.

## Findings and follow-up

Review public access boundaries and least privilege first. These are proposed changes for a separate infrastructure review. Some registry rules conflict with the intended public demo or require features that incur charges.

| Guard rule | Resources and recommendation |
| --- | --- |
| LAMBDA_FUNCTION_PUBLIC_ACCESS_PROHIBITED | Review PlaygroundUrlInvokePermission and RiskFeaturesValidatorPermission. The site intentionally permits public URL access. Keep InvokedViaFunctionUrl true. The validator uses the AppConfig service principal and SourceAccount. Check whether SourceArn can be scoped further before changing it. |
| LAMBDA_NO_WILDCARD_PRINCIPALS | PlaygroundUrlInvokePermission uses Principal '*'. To make it private, first migrate clients to authenticated access and restrict the principal. |
| IAM_POLICYDOCUMENT_NO_WILDCARD_RESOURCE | Review Resource on BrokerRole, DeveloperRole, EnforceRole, ExplainRole, ReconcileRole, ReviewRole, SignerRole and VerifyRole. Scope Allow statements to specific ARNs where supported. Preserve broad explicit denies. |
| IAM_NO_INLINE_POLICY_CHECK | Review role Policies across 13 roles. Move reusable permissions to ManagedPolicyArns after checking the effective grants. |
| S3_BUCKET_NO_PUBLIC_RW_ACL | EvidenceBucket and TrailBucket already set all four public access blocks. Neither declares a public ACL. Check actual ownership and ACL settings before treating the absent AccessControl property as exposure. |
| S3_BUCKET_SSL_REQUESTS_ONLY | Add a deny for insecure transport to the bucket policies, preserving CloudTrail delivery permissions. |
| DYNAMODB_TABLE_MUST_BE_ENCRYPTED | Table and MandatesTable lack an explicit SSESpecification. Check live encryption before making any claim about plaintext storage. |
| DYNAMODB_TABLE_ENCRYPTED_KMS | For both tables, evaluate SSEType and KMSMasterKeyId if a customer-managed key is required. |
| CLOUD_TRAIL_ENCRYPTION_ENABLED | GateTrail has no KMSKeyId. TrailBucket specifies AES256. Plan KMS key permissions before switching. |
| CMK_BACKING_KEY_ROTATION_ENABLED | SignerKey and PlaygroundKey are asymmetric signing keys. Use a planned key rollover with verification of existing signatures instead of blindly applying EnableKeyRotation. |
| DYNAMODB_PITR_ENABLED | Evaluate PointInTimeRecoverySpecification on both tables and test restoration. |
| CLOUD_TRAIL_CLOUD_WATCH_LOGS_ENABLED | Evaluate CloudWatchLogsLogGroupArn and CloudWatchLogsRoleArn on GateTrail. |
| CLOUDTRAIL_S3_DATAEVENTS_ENABLED | Add scoped S3 data EventSelectors if object auditing is needed. The trail currently records management writes. |
| MULTI_REGION_CLOUD_TRAIL_ENABLED | Consider IsMultiRegionTrail for broader coverage after checking organization-wide trails. |
| S3_BUCKET_VERSIONING_ENABLED | Evaluate VersioningConfiguration on both buckets, including noncurrent-version retention. |
| S3_BUCKET_DEFAULT_LOCK_ENABLED | Evaluate ObjectLockConfiguration on both buckets only when immutable retention is required. Check compatibility with evidence expiry. |
| S3_BUCKET_LOGGING_ENABLED | Consider LoggingConfiguration for both buckets with a separate log destination and retention policy. |
| S3_BUCKET_REPLICATION_ENABLED | Consider ReplicationConfiguration for both buckets only if recovery requirements warrant a second location. |
| SECURITY_GROUP_DESCRIPTION_RULE | Add Description to the existing ReplaySecurityGroup loopback egress rule. Keep its destination unchanged. |

### Example property fragments for review

```yaml
# Bucket policy statement. Scope Resource to both the bucket and its objects.
Effect: Deny
Principal: "*"
Action: "s3:*"
Resource:
  - !GetAtt EvidenceBucket.Arn
  - !Sub "${EvidenceBucket.Arn}/*"
Condition:
  Bool:
    aws:SecureTransport: "false"  # Reject insecure requests.
---
# DynamoDB table properties. Review cost and access before enabling.
SSESpecification:
  SSEEnabled: true  # Declare the encryption intent explicitly.
  SSEType: KMS      # Evaluate the key policy for all table consumers.
PointInTimeRecoverySpecification:
  PointInTimeRecoveryEnabled: true  # Allow recovery to an earlier point.
```

Re-run Guard and inspect the CloudFormation change set after any remediation. Test broker enforcement, signature verification and the public dashboard before release.
