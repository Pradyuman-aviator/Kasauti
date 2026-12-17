"""Offline attestation verification with a pinned public key (§9.4).

Used by Stage 2 (checks 1-9) and by the broker. Refusal reasons follow the
§6.3 message style so they can be shown in AppConfig's error.
"""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils

from .dsse import PAYLOAD_TYPE, Envelope, pae
from .statement import PREDICATE_TYPE, STATEMENT_TYPE


class Refused(Exception):
    def __init__(self, check: int, reason: str):
        super().__init__(reason)
        self.check, self.reason = check, reason


def load_public_key(data: bytes) -> ec.EllipticCurvePublicKey:
    key = (serialization.load_pem_public_key(data) if data.lstrip().startswith(b"-----")
           else serialization.load_der_public_key(data))
    if not isinstance(key, ec.EllipticCurvePublicKey) or key.curve.name != "secp256r1":
        raise ValueError("pinned key must be ECDSA P-256")
    return key


def parse_envelope(obj: Any) -> Envelope:
    """Strictly parse stored envelope JSON; anything malformed is a check-2 refusal, never a crash."""
    try:
        if not isinstance(obj, dict) or not isinstance(obj.get("payload"), str):
            raise ValueError("not an envelope object")
        sigs = obj.get("signatures") or []
        if not isinstance(sigs, list):
            raise ValueError("signatures is not a list")
        return Envelope(base64.b64decode(obj["payload"], validate=True), sigs, obj["payloadType"])
    except (KeyError, TypeError, ValueError) as exc:
        raise Refused(2, f"Kasauti: malformed attestation envelope ({exc})") from None


def verify_signature(env: Envelope, public_key: ec.EllipticCurvePublicKey) -> dict[str, Any]:
    if env.payload_type != PAYLOAD_TYPE:
        raise Refused(2, "Kasauti: unexpected payload type")
    digest = hashlib.sha256(pae(env.payload_type, env.payload)).digest()
    for s in env.signatures:
        try:
            sig = base64.b64decode(s["sig"], validate=True)
            if not sig:
                continue
            public_key.verify(sig, digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
            break
        except (InvalidSignature, ValueError, KeyError, TypeError):
            continue
    else:
        raise Refused(2, "Kasauti: signature invalid")
    try:
        st = env.statement()
    except ValueError:  # includes JSONDecodeError and UnicodeDecodeError
        st = None
    if not isinstance(st, dict):
        raise Refused(2, "Kasauti: signed payload is not a JSON statement")
    if st.get("_type") != STATEMENT_TYPE or st.get("predicateType") != PREDICATE_TYPE:
        raise Refused(2, "Kasauti: not a Kasauti config-verification statement")
    return st


@dataclass
class Expected:
    """What the deployment actually is, as Stage 2 or the broker sees it."""
    app: str
    profile: str
    version: Any
    content_sha256: str
    env_id: str
    env_name: str
    policy_digest: str
    baseline_version: Any
    snapshot_digest: str | None = None
    inventory_epoch: Any = None
    revoked: set[str] = field(default_factory=set)
    now: datetime | None = None


def check_bindings(st: dict[str, Any], exp: Expected, attestation_id: str | None = None) -> dict[str, Any]:
    """Stage 2 checks 3-9. Raises Refused with the first failing check; a malformed statement refuses."""
    try:
        return _check_bindings(st, exp, attestation_id)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        raise Refused(3, f"Kasauti: malformed attestation statement ({type(exc).__name__}: {exc})") from None


def _check_bindings(st: dict[str, Any], exp: Expected, attestation_id: str | None) -> dict[str, Any]:
    p = st["predicate"]
    subj = st["subject"][0]
    name = f"appconfig://{exp.app}/{exp.profile}/{exp.version}"
    if subj["digest"].get("sha256") != exp.content_sha256:
        raise Refused(3, f"Kasauti: attestation is for different content (sha256:{subj['digest'].get('sha256', '')[:8]}...)")
    if subj["name"] != name:
        raise Refused(3, f"Kasauti: attestation is for {subj['name']}, not {name}")
    if p["environment"].get("id") != exp.env_id:
        raise Refused(3, f"Kasauti: attestation is for env {p['environment'].get('name')}, not {exp.env_name}")
    if p["policy"].get("digest") != exp.policy_digest:
        raise Refused(4, "Kasauti: policy changed since verification. Re-verify")
    if str(p["baseline"].get("version")) != str(exp.baseline_version) or (  # AWS returns versions as strings
            exp.snapshot_digest and p["baseline"].get("snapshotDigest") != exp.snapshot_digest):
        raise Refused(5, "Kasauti: environment changed since verification")
    if exp.inventory_epoch is not None and (p.get("inventory") or {}).get("epoch") != exp.inventory_epoch:
        raise Refused(6, "Kasauti: inventory changed since verification")
    now = exp.now or datetime.now(timezone.utc)
    expires = datetime.strptime(p["expiresAt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if now > expires:
        raise Refused(7, "Kasauti: attestation expired")
    run = (p.get("evidence") or {}).get("run")      # the index id is unsigned; the run id is signed
    if (attestation_id and attestation_id in exp.revoked) or (run and f"att_{run}" in exp.revoked):
        raise Refused(7, "Kasauti: attestation revoked")
    verdict = p.get("verificationResult")
    approvals = p.get("approvals") or []
    if verdict == "REVIEW_REQUIRED":
        if not any(a.get("approver") and a.get("approver") != p.get("requester") for a in approvals):
            raise Refused(8, "Kasauti: review approval missing")
    elif verdict != "PASS":
        raise Refused(8, f"Kasauti: verdict {verdict} does not allow deployment")
    if p.get("purpose") not in ("deploy", "repair", "rollback"):
        raise Refused(9, f"Kasauti: purpose {p.get('purpose')} cannot deploy")
    return p
