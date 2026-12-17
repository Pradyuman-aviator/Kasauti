"""In-memory stand-ins for the DynamoDB table and AppConfig client the reader uses (tests, demo).

They support only the expressions ``aws_reader`` sends and raise on anything else,
so a change to the reader's queries fails loudly instead of passing silently.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


class UnsupportedExpression(Exception):
    pass


@dataclass
class MemoryTable:
    items: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)

    def put_item(self, Item: dict[str, Any], **kw: Any) -> None:  # noqa: N803 (boto3 names)
        if kw.get("ConditionExpression") == "attribute_not_exists(pk)" and (Item["pk"], Item["sk"]) in self.items:
            raise UnsupportedExpression("conditional put failed")
        self.items[(Item["pk"], Item["sk"])] = dict(Item)

    def get_item(self, Key: dict[str, Any]) -> dict[str, Any]:  # noqa: N803
        it = self.items.get((Key["pk"], Key["sk"]))
        return {"Item": dict(it)} if it else {}

    def query(self, KeyConditionExpression: str, ExpressionAttributeValues: dict[str, Any],  # noqa: N803
              **_: Any) -> dict[str, Any]:
        vals = ExpressionAttributeValues
        if KeyConditionExpression == "pk = :pk":
            hits = [it for (pk, _sk), it in self.items.items() if pk == vals[":pk"]]
        elif KeyConditionExpression == "pk = :pk AND sk >= :from":
            hits = [it for (pk, sk), it in self.items.items() if pk == vals[":pk"] and sk >= vals[":from"]]
        else:
            raise UnsupportedExpression(KeyConditionExpression)
        return {"Items": [dict(it) for it in sorted(hits, key=lambda it: it["sk"])]}

    def scan(self, FilterExpression: str, ExpressionAttributeValues: dict[str, Any], **_: Any) -> dict[str, Any]:  # noqa: N803
        if FilterExpression != "begins_with(pk, :p)":
            raise UnsupportedExpression(FilterExpression)
        p = ExpressionAttributeValues[":p"]
        return {"Items": [dict(it) for (pk, _sk), it in self.items.items() if pk.startswith(p)]}


@dataclass
class MemoryAppConfigClient:
    """``list_deployments`` with the DeploymentSummary fields the reader uses."""

    deployments: dict[tuple[str, str], list[dict[str, Any]]] = field(default_factory=dict)

    def complete(self, app: str, env: str, profile: str, version: Any, completed_at: float,
                 state: str = "COMPLETE") -> int:
        deps = self.deployments.setdefault((app, env), [])
        n = len(deps) + 1
        at = datetime.fromtimestamp(completed_at, timezone.utc)
        deps.append({"DeploymentNumber": n, "ConfigurationProfileId": profile, "ConfigurationVersion": str(version),
                     "State": state, "StartedAt": at, "CompletedAt": at})
        return n

    def list_deployments(self, ApplicationId: str, EnvironmentId: str, **_: Any) -> dict[str, Any]:  # noqa: N803
        return {"Items": list(reversed(self.deployments.get((ApplicationId, EnvironmentId), [])))}
