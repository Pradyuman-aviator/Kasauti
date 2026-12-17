"""Fixed synthetic probes for the deployed replay worker."""

import os
import socket
from collections.abc import Callable
from typing import Any

from kasauti.capture.runtime import dependency_call
from kasauti.capture.tape import TapeMiss
from kasauti.sandbox.iam import AWS_CREDENTIAL_ENV, AWS_CREDENTIAL_FILES

_deliveries = 0


def _network_denied(call: Callable[[], Any]) -> bool:
    try:
        call()
    except TapeMiss:
        return True
    return False


def _unexpected_live_dependency() -> None:
    raise RuntimeError("Replay bypassed the isolation probe tape")


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    global _deliveries
    family = event["family"]
    if family == "network":
        body = {
            "socket_denied": _network_denied(socket.socket),
            "dns_denied": _network_denied(lambda: socket.getaddrinfo("sandbox-probe.invalid", 443)),
        }
    elif family == "iam":
        body = {
            "credential_environment_absent": not AWS_CREDENTIAL_ENV.intersection(os.environ),
            "credential_files_disabled": all(os.environ.get(key) == os.devnull for key in AWS_CREDENTIAL_FILES),
            "metadata_disabled": os.environ.get("AWS_EC2_METADATA_DISABLED") == "true",
        }
    elif family == "process":
        _deliveries += 1
        body = {"deliveries": _deliveries}
    elif family == "dependency":
        body = {"value": dependency_call("isolation.probe", {}, _unexpected_live_dependency)}
    else:
        raise ValueError("Unknown isolation family")
    return {"statusCode": 200, "body": body}
