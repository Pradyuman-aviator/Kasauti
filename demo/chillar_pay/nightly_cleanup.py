"""Chillar Pay `nightly_cleanup`: cancels UPI AutoPay mandates listed in `cleanup-plan` (SIMULATED).

The latent bug, modelled on Cloudflare 20 Feb 2026: an empty `pending_delete`
list is read as "every mandate in the selected state".

The job talks to its data through a small client, so Kasauti can replay it
against a read-only inventory snapshot and count destructive calls instead of
executing them (§7.8). In AWS the client wraps DynamoDB, and destructive calls
go through the scope guard.
"""

from __future__ import annotations

from typing import Any, Protocol

from kasauti.configaccess import get_config


class MandateClient(Protocol):
    def list_mandates(self, status: str) -> list[dict[str, Any]]: ...
    def cancel_mandate(self, mandate_id: str) -> None: ...
    def delete_merchant(self, merchant_id: str) -> None: ...


def run(client: MandateClient) -> dict[str, Any]:
    plan = get_config("cleanup-plan")
    wanted = set(plan.get("pending_delete") or [])
    selected = client.list_mandates(status=plan.get("selected_status", "SELECTED"))
    cancelled = 0
    for m in selected:
        if not wanted or m["id"] in wanted:          # empty means "all": the latent bug
            client.cancel_mandate(m["id"])
            cancelled += 1
    for merchant_id in plan.get("delete_merchants") or []:
        client.delete_merchant(merchant_id)
    return {"cancelled": cancelled, "merchants_deleted": len(plan.get("delete_merchants") or [])}


def handler(event: dict[str, Any], context: Any = None, client: MandateClient | None = None) -> dict[str, Any]:
    if client is None:  # pragma: no cover - AWS path, wired in #23
        raise RuntimeError("nightly_cleanup needs a MandateClient")
    return {"statusCode": 200, "body": run(client)}
