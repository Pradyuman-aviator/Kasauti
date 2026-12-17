"""DSSE envelopes (github.com/secure-systems-lab/dsse) for in-toto statements (§9.2)."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any

PAYLOAD_TYPE = "application/vnd.in-toto+json"


def pae(payload_type: str, payload: bytes) -> bytes:
    """Pre-Authentication Encoding: DSSEv1 SP len(type) SP type SP len(body) SP body."""
    t = payload_type.encode()
    return b"DSSEv1 %d %s %d %s" % (len(t), t, len(payload), payload)


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


@dataclass
class Envelope:
    payload: bytes
    signatures: list[dict[str, str]]          # [{"keyid": ..., "sig": base64(DER)}]
    payload_type: str = PAYLOAD_TYPE

    def to_json(self) -> dict[str, Any]:
        return {"payloadType": self.payload_type,
                "payload": base64.b64encode(self.payload).decode(),
                "signatures": self.signatures}

    def dumps(self) -> str:
        return json.dumps(self.to_json(), indent=2)

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Envelope:
        return cls(base64.b64decode(d["payload"]), list(d.get("signatures") or []), d["payloadType"])

    @classmethod
    def loads(cls, s: str) -> Envelope:
        return cls.from_json(json.loads(s))

    def statement(self) -> dict[str, Any]:
        return json.loads(self.payload)
