import base64
import hashlib
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from kasauti.attest.dsse import PAYLOAD_TYPE, Envelope, pae
from kasauti.attest.signer import LocalSigner, sign_statement
from kasauti.attest.statement import build_statement, sha256_hex
from kasauti.attest.verifier import Expected, Refused, check_bindings, load_public_key, verify_signature

CONTENT = b'{"device_rules": {"new_device": {"fallback": "step_up"}}}'
NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)


def make(signer, **kw):
    args = dict(app="chillar-pay", profile="risk-features", version=43, content=CONTENT,
                environment={"id": "envprod", "name": "prod"}, purpose="repair",
                baseline={"version": 42, "snapshotDigest": "snap1"}, policy={"id": "pol_88", "digest": "pd1"},
                verdict="PASS", deployment={"strategyId": "lin20-5m", "strategyDigest": "sd1"}, now=NOW)
    args.update(kw)
    return sign_statement(build_statement(**args), signer)


def expected(**kw):
    e = dict(app="chillar-pay", profile="risk-features", version=43, content_sha256=sha256_hex(CONTENT),
             env_id="envprod", env_name="prod", policy_digest="pd1", baseline_version=42,
             snapshot_digest="snap1", now=NOW + timedelta(hours=1))
    e.update(kw)
    return Expected(**e)


@pytest.fixture(scope="module")
def signer():
    return LocalSigner()


def test_valid_envelope_verifies(signer):
    env = make(signer)
    st = verify_signature(Envelope.loads(env.dumps()), load_public_key(signer.public_key_der()))
    assert check_bindings(st, expected())["verificationResult"] == "PASS"


def test_one_changed_byte_fails_signature(signer):
    env = make(signer)
    tampered = Envelope(env.payload.replace(b"repair", b"repaiR"), env.signatures)
    with pytest.raises(Refused) as e:
        verify_signature(tampered, load_public_key(signer.public_key_der()))
    assert e.value.check == 2


def test_other_key_fails(signer):
    env = make(signer)
    with pytest.raises(Refused):
        verify_signature(env, load_public_key(LocalSigner().public_key_der()))


@pytest.mark.parametrize("override,check,text", [
    ({"content_sha256": "00" * 32}, 3, "different content"),
    ({"env_id": "envstaging", "env_name": "staging"}, 3, "for env prod, not staging"),
    ({"policy_digest": "pd2"}, 4, "policy changed"),
    ({"baseline_version": 41}, 5, "environment changed"),
    ({"now": NOW + timedelta(days=2)}, 7, "expired"),
])
def test_binding_refusals(signer, override, check, text):
    st = verify_signature(make(signer), load_public_key(signer.public_key_der()))
    with pytest.raises(Refused) as e:
        check_bindings(st, expected(**override))
    assert e.value.check == check and text in e.value.reason


def test_review_required_needs_independent_approver(signer):
    st = verify_signature(make(signer, verdict="REVIEW_REQUIRED", requester="role/agent",
                               approvals=[{"approver": "role/agent"}]), load_public_key(signer.public_key_der()))
    with pytest.raises(Refused) as e:
        check_bindings(st, expected())
    assert e.value.check == 8
    st2 = verify_signature(make(signer, verdict="REVIEW_REQUIRED", requester="role/agent",
                                approvals=[{"approver": "role/risk-owner"}]), load_public_key(signer.public_key_der()))
    assert check_bindings(st2, expected())


@pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl not installed")
def test_openssl_verifies_offline(signer, tmp_path):
    env = make(signer)
    (tmp_path / "pub.der").write_bytes(signer.public_key_der())
    (tmp_path / "msg").write_bytes(pae(PAYLOAD_TYPE, env.payload))
    (tmp_path / "sig").write_bytes(base64.b64decode(env.signatures[0]["sig"]))
    r = subprocess.run(["openssl", "dgst", "-sha256", "-keyform", "DER", "-verify", str(tmp_path / "pub.der"),
                        "-signature", str(tmp_path / "sig"), str(tmp_path / "msg")], capture_output=True, text=True)
    assert "Verified OK" in r.stdout, r.stdout + r.stderr
    assert hashlib.sha256(CONTENT).hexdigest() == env.statement()["subject"][0]["digest"]["sha256"]


def test_baseline_version_matches_across_string_and_int(signer):
    # AppConfig returns ConfigurationVersion as a string; state readers may hold an int.
    st = verify_signature(make(signer, baseline={"version": "42", "snapshotDigest": "snap1"}),
                          load_public_key(signer.public_key_der()))
    assert check_bindings(st, expected(baseline_version=42))
