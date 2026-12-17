"""Signing DSSE envelopes with ECDSA P-256 (§9.3).

KmsSigner: `kms:Sign` with MessageType=DIGEST over SHA-256(PAE), which avoids
the 4096-byte RAW limit; KMS returns a DER signature.
LocalSigner: the same algorithm with a local key, for tests and `make judge`.
"""

from __future__ import annotations

import base64
import hashlib
from typing import Any, Protocol

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils

from .dsse import PAYLOAD_TYPE, Envelope, canonical, pae


class Signer(Protocol):
    keyid: str

    def sign_digest(self, digest: bytes) -> bytes: ...
    def public_key_der(self) -> bytes: ...


class LocalSigner:
    def __init__(self, key: ec.EllipticCurvePrivateKey | None = None, keyid: str = "local-test-key"):
        self.key = key or ec.generate_private_key(ec.SECP256R1())
        self.keyid = keyid

    def sign_digest(self, digest: bytes) -> bytes:
        return self.key.sign(digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))

    def public_key_der(self) -> bytes:
        return self.key.public_key().public_bytes(serialization.Encoding.DER,
                                                  serialization.PublicFormat.SubjectPublicKeyInfo)


class KmsSigner:
    def __init__(self, key_id: str, client: Any = None):
        if client is None:
            import boto3  # lazy: only needed in AWS
            client = boto3.client("kms")
        self.kms, self.keyid = client, key_id

    def sign_digest(self, digest: bytes) -> bytes:
        out = self.kms.sign(KeyId=self.keyid, Message=digest, MessageType="DIGEST",
                            SigningAlgorithm="ECDSA_SHA_256")
        return out["Signature"]

    def public_key_der(self) -> bytes:
        return self.kms.get_public_key(KeyId=self.keyid)["PublicKey"]


def sign_statement(statement: dict[str, Any], signer: Signer) -> Envelope:
    payload = canonical(statement)
    digest = hashlib.sha256(pae(PAYLOAD_TYPE, payload)).digest()
    sig = signer.sign_digest(digest)
    return Envelope(payload, [{"keyid": signer.keyid, "sig": base64.b64encode(sig).decode()}])
