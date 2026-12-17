"""Credential-environment hygiene and IAM policy simulator evidence."""

from collections.abc import Iterable
from typing import Any

AWS_CREDENTIAL_ENV = frozenset({
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "AWS_SECURITY_TOKEN",
    "AWS_WEB_IDENTITY_TOKEN_FILE",
    "AWS_ROLE_ARN",
    "AWS_CONTAINER_CREDENTIALS_FULL_URI",
    "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
    "AWS_CONTAINER_AUTHORIZATION_TOKEN",
    "AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE",
    "AWS_PROFILE",
    "AWS_DEFAULT_PROFILE",
})

# Pointed at an empty file in the child, so boto3 can't fall back to ~/.aws on disk.
AWS_CREDENTIAL_FILES = ("AWS_SHARED_CREDENTIALS_FILE", "AWS_CONFIG_FILE")


def verify_denied_permissions(
    client: Any, role_arn: str, permissions: Iterable[tuple[str, str]], *, source_function_arn: str | None = None
) -> dict[tuple[str, str], str]:
    """Collect complete deny decisions for explicit action/resource pairs."""
    pairs = tuple(dict.fromkeys(permissions))
    if not pairs:
        raise ValueError("Supply at least one action and resource to verify")
    decisions = {}
    context = {}
    if source_function_arn is not None:
        context["ContextEntries"] = [{
            "ContextKeyName": "lambda:SourceFunctionArn",
            "ContextKeyValues": [source_function_arn],
            "ContextKeyType": "string",
        }]
    for action, resource in pairs:
        response = client.simulate_principal_policy(
            PolicySourceArn=role_arn,
            ActionNames=[action],
            ResourceArns=[resource],
            **context,
        )
        matches = response["EvaluationResults"]
        if response.get("IsTruncated") or len(matches) != 1:
            raise RuntimeError(f"Incomplete IAM simulation for {action} on {resource}")
        result = matches[0]
        if (
            result.get("EvalActionName", "").lower() != action.lower()
            or result.get("EvalResourceName") != resource
            or result.get("MissingContextValues")
        ):
            raise RuntimeError(f"Incomplete IAM simulation for {action} on {resource}")
        decision = result.get("EvalDecision")
        if decision not in {"implicitDeny", "explicitDeny"}:
            raise RuntimeError(f"IAM simulation did not deny {action} on {resource}")
        decisions[action, resource] = decision
    return decisions
