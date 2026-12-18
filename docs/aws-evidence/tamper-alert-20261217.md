# Real-time gate tamper alert in AWS (MEASURED, 17 Dec 2026)

Reproduce from `packages/engine`: `AWS_PROFILE=<profile> python -m demo.aws_tamper`. The test never touches the real
gate: it attaches the AWS-owned extension `AWS.AppConfig.DeploymentNotificationsToEventBridge` to a throwaway
AppConfig application, calls `DeleteExtensionAssociation` (the API that would remove Kasauti's Stage 2 hook), waits
for the alert, then deletes the application.

| Run | Result | Evidence |
|---|---|---|
| 1 (11:22 UTC, about 2 min after the new trail started logging) | **No alert within 900 s.** CloudTrail recorded the call, but it never reached EventBridge; the script's cleanup `DeleteApplication` 15 min later did reach it and was correctly ignored (not the guarded app). Consistent with a newly created trail not yet forwarding events. | [`tamper-alert-20261217T112206Z.json`](tamper-alert-20261217T112206Z.json) |
| 2 (11:39 UTC) | **`GATE_TAMPER` alert 31 s after the call**, naming the IAM user, region, event ID and association; published to the SNS alert topic | [`tamper-alert-20261217T113905Z.json`](tamper-alert-20261217T113905Z.json) |

The 5-minute reconciler (`GATE_REMOVED`) remains the backstop for the warm-up window and for anyone who removes the
push path first. Source IP and account ID are masked.
