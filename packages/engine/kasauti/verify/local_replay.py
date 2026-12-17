"""In-process replay of requests under a config snapshot (local engine).

This is the local stand-in for the sandbox (§7.2): the same handler code runs
with ``get_config`` served from a snapshot. The AWS sandbox (#6) adds process
isolation, the tape server and network isolation around the same idea.
"""

from __future__ import annotations

import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from kasauti.capture.tape import TapeMiss
from kasauti.configaccess import config_override

Handler = Callable[[dict[str, Any], Any], dict[str, Any]]


@dataclass
class Behaviour:
    """The observable behaviour of one request (§10.3, simplified)."""
    status: int | None
    body: dict[str, Any]
    exception: str | None = None
    config_reads: list[dict[str, Any]] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return {"status": self.status, "body": self.body, "outcome": {"exception": self.exception},
                "config_reads": self.config_reads}


def run_one(handler: Handler, request: dict[str, Any], snapshot: dict[str, Any]) -> Behaviour:
    with config_override(snapshot) as reads:
        try:
            resp = handler(request, None)
            return Behaviour(resp.get("statusCode"), resp.get("body") or {}, None, list(reads))
        except TapeMiss:
            raise
        except Exception as exc:  # a crash is behaviour too
            sig = f"{type(exc).__name__}: {traceback.extract_tb(exc.__traceback__)[-1].name}"
            return Behaviour(None, {}, sig, list(reads))


def snapshot(profile: str, data: dict[str, Any], version: Any) -> dict[str, Any]:
    return {profile: {"version": version, "data": data}}
