"""Gate integrity check (§12.6, issue #38).

The Stage 2 extension only protects an application while it is associated with
it. Someone with enough IAM rights could delete the association, deploy, and
put it back. The reconciler runs this check every 5 minutes and raises a
GATE_REMOVED alert when the association is missing or points at another
extension, so the window is bounded and the event is recorded.
"""

from __future__ import annotations

from typing import Any


def _ext_id(ref: str) -> str:
    """Extension id from an id or ARN (arn:...:extension/<id>/<version>)."""
    if ":extension/" in ref:
        return ref.split(":extension/", 1)[1].split("/")[0]
    return ref


def check_gate(appconfig: Any, app_arn: str, extension: str) -> dict[str, Any] | None:
    """None when the extension is associated with the application, else an alert."""
    want = _ext_id(extension)
    found, token = [], None
    while True:
        kw = {"ResourceIdentifier": app_arn, **({"NextToken": token} if token else {})}
        page = appconfig.list_extension_associations(**kw)
        found += [_ext_id(i.get("ExtensionArn", "")) for i in page.get("Items", [])]
        token = page.get("NextToken")
        if not token:
            break
    if want in found:
        return None
    return {"state": "GATE_REMOVED", "app": app_arn, "extension": want, "associated": found,
            "why": "the Kasauti Stage 2 extension is not associated with this application; "
                   "deployments are not being checked"}
