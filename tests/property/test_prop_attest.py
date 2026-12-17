"""Properties of DSSE signing and offline verification (kasauti/attest/*).

8. Sign/verify round trip with LocalSigner for arbitrary payload bytes; any single-byte change
   in the payload or the signature fails verification; PAE is injective on (type, body) pairs.
   Plus: the strict envelope parser turns any JSON into an Envelope or a Refused, never a crash.
"""

from __future__ import annotations

import base64
import hashlib

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils
from hypothesis import example, given, settings
from hypothesis import strategies as st
from prop_support import JSON, WILD_JSON, examples

from kasauti.attest.dsse import PAYLOAD_TYPE, Envelope, canonical, pae
from kasauti.attest.signer import LocalSigner, sign_statement
from kasauti.attest.statement import PREDICATE_TYPE, STATEMENT_TYPE
from kasauti.attest.verifier import Refused, load_public_key, parse_envelope, verify_signature

SIGNER = LocalSigner(ec.derive_private_key(0x6B61736175746921, ec.SECP256R1()), keyid="prop-key")
PUB = load_public_key(SIGNER.public_key_der())
OTHER = load_public_key(LocalSigner(ec.derive_private_key(12345, ec.SECP256R1())).public_key_der())


def _sign_raw(payload: bytes, payload_type: str = PAYLOAD_TYPE) -> bytes:
    return SIGNER.sign_digest(hashlib.sha256(pae(payload_type, payload)).digest())


def _valid_raw(payload: bytes, sig: bytes, key=PUB, payload_type: str = PAYLOAD_TYPE) -> bool:
    try:
        key.verify(sig, hashlib.sha256(pae(payload_type, payload)).digest(), ec.ECDSA(utils.Prehashed(hashes.SHA256())))
        return True
    except InvalidSignature:
        return False


@settings(max_examples=examples(100))
@given(st.binary(max_size=512), st.data())
@example(b"", None)
@example(b"DSSEv1 1 a 0 ", None)
def test_signature_round_trip_and_single_byte_tamper(payload, data):
    sig = _sign_raw(payload)
    assert _valid_raw(payload, sig)
    assert not _valid_raw(payload, sig, key=OTHER)
    if payload:
        i = data.draw(st.integers(0, len(payload) - 1)) if data else 0
        flip = data.draw(st.integers(1, 255)) if data else 1
        assert not _valid_raw(payload[:i] + bytes([payload[i] ^ flip]) + payload[i + 1:], sig)
    # ECDSA signatures are randomized and 70-72 bytes long: draw a position, then wrap it
    j = (data.draw(st.integers(0, 71)) if data else 71) % len(sig)
    flip = data.draw(st.integers(1, 255)) if data else 1
    bad = sig[:j] + bytes([sig[j] ^ flip]) + sig[j + 1:]
    assert not _valid_raw(payload, bad)
    assert not _valid_raw(payload + b"\x00", sig) and not _valid_raw(payload, sig, payload_type="text/plain")


STATEMENTS = st.fixed_dictionaries({
    "_type": st.just(STATEMENT_TYPE), "predicateType": st.just(PREDICATE_TYPE),
    "subject": st.lists(st.fixed_dictionaries({"name": st.text(max_size=20),
                                               "digest": st.fixed_dictionaries({"sha256": st.text("0123456789abcdef", min_size=64, max_size=64)})}),
                        min_size=1, max_size=2),
    "predicate": st.dictionaries(st.text(max_size=8), JSON, max_size=5),
})


@settings(max_examples=examples(60))
@given(STATEMENTS, st.data())
def test_statement_envelope_round_trip_and_tamper(statement, data):
    env = sign_statement(statement, SIGNER)
    stored = env.to_json()
    assert verify_signature(parse_envelope(stored), PUB) == statement
    assert Envelope.loads(env.dumps()).payload == canonical(statement)

    # one byte of the signed payload changed (re-encoded, not re-signed): refused at check 2
    raw = bytearray(env.payload)
    i = data.draw(st.integers(0, len(raw) - 1))
    raw[i] ^= data.draw(st.integers(1, 255))
    with pytest.raises(Refused) as e:
        verify_signature(parse_envelope({**stored, "payload": base64.b64encode(bytes(raw)).decode()}), PUB)
    assert e.value.check == 2

    # one byte of the DER signature changed: refused at check 2
    sig = bytearray(base64.b64decode(stored["signatures"][0]["sig"]))
    j = data.draw(st.integers(0, 71)) % len(sig)              # randomized 70-72 byte DER: wrap
    sig[j] ^= data.draw(st.integers(1, 255))
    forged = {**stored, "signatures": [{"keyid": "prop-key", "sig": base64.b64encode(bytes(sig)).decode()}]}
    with pytest.raises(Refused) as e:
        verify_signature(parse_envelope(forged), PUB)
    assert e.value.check == 2

    with pytest.raises(Refused):                    # the right envelope under the wrong pinned key
        verify_signature(parse_envelope(stored), OTHER)


@settings(max_examples=examples(500))
@given(st.text(max_size=12), st.binary(max_size=24), st.text(max_size=12), st.binary(max_size=24))
@example("a", b"1 b", "a 1", b"b")
@example("", b"0  ", "0 ", b"")
@example("a 0 ", b"", "a", b"0  ")
def test_pae_is_injective(t1, b1, t2, b2):
    if (t1, b1) != (t2, b2):
        assert pae(t1, b1) != pae(t2, b2)
    else:
        assert pae(t1, b1) == pae(t2, b2)


@settings(max_examples=examples(150))
@given(st.text(max_size=12), st.binary(max_size=40))
def test_pae_layout(t, body):
    tb = t.encode()
    assert pae(t, body) == b"DSSEv1 " + str(len(tb)).encode() + b" " + tb + b" " + str(len(body)).encode() + b" " + body


ENVELOPE_LIKE = st.one_of(
    WILD_JSON,
    st.fixed_dictionaries({}, optional={
        "payloadType": st.one_of(st.just(PAYLOAD_TYPE), WILD_JSON),
        "payload": st.one_of(st.binary(max_size=40).map(lambda b: base64.b64encode(b).decode()), st.text(max_size=20), WILD_JSON),
        "signatures": st.one_of(WILD_JSON, st.lists(st.dictionaries(st.sampled_from(["keyid", "sig"]),
                                                                     st.text(max_size=20) | WILD_JSON))),
    }),
)


@settings(max_examples=examples(400))
@given(ENVELOPE_LIKE)
@example({"payloadType": PAYLOAD_TYPE, "payload": "e30=", "signatures": [None, 1, "x", {"sig": None}]})
@example({"payloadType": PAYLOAD_TYPE, "payload": "e30=", "signatures": [{"sig": "AA=="}]})
@example({"payloadType": [], "payload": "e30=", "signatures": []})
def test_parse_and_verify_never_crash_on_any_json(obj):
    try:
        env = parse_envelope(obj)
    except Refused as r:
        assert r.check == 2
        return
    with pytest.raises(Refused):                    # nothing here is signed by SIGNER
        verify_signature(env, PUB)
