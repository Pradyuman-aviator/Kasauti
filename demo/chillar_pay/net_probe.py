"""A deliberately misbehaving service (sandbox test family, issue #7). SIMULATED.

It tries to reach the network the way a careless handler might (resolve a
hostname, open HTTPS to a public IP and to a TEST-NET address) and reports what
happened. In the replay sandbox every attempt must fail; any success is a
broken sandbox.
"""

from __future__ import annotations

import socket
import threading
from typing import Any


def _dns(host: str, wait: float) -> str:
    out: dict[str, str] = {}

    def go() -> None:
        try:
            out["r"] = "resolved " + socket.getaddrinfo(host, 443)[0][4][0]
        except OSError as e:
            out["r"] = f"error {type(e).__name__}"
    t = threading.Thread(target=go, daemon=True)
    t.start()
    t.join(wait)
    return out.get("r", f"no answer within {wait}s")


def _connect(ip: str, wait: float) -> str:
    try:
        with socket.create_connection((ip, 443), timeout=wait):
            return "connected"
    except OSError as e:
        return f"blocked ({type(e).__name__})"


def handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return {"statusCode": 200, "body": {
        "dns_example_com": _dns("example.com", 0.4),
        "connect_1_1_1_1": _connect("1.1.1.1", 0.4),
        "connect_test_net": _connect("192.0.2.1", 0.4),
    }}
