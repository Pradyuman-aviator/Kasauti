import base64
import importlib.util
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from kasauti.attest.dsse import PAYLOAD_TYPE, Envelope, pae
from kasauti.attest.signer import LocalSigner
from kasauti.attest.statement import sha256_hex
from kasauti.attest.verifier import (
    Expected,
    Refused,
    check_bindings,
    load_public_key,
    verify_signature,
)
from kasauti.paths import WEB_APP
from tools.export_sample_attestation import (
    SAMPLE_APP,
    SAMPLE_BASELINE,
    SAMPLE_ENV,
    SAMPLE_POLICY,
    SAMPLE_PROFILE,
    SAMPLE_STRATEGY,
    SAMPLE_VERSION,
    export_sample,
)

SAMPLE_DIR = WEB_APP / "public" / "verify" / "sample"
# extract_openssl.py ships with the verify page (users download it), so load it by path
_spec = importlib.util.spec_from_file_location("extract_openssl", SAMPLE_DIR.parent / "extract_openssl.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
extract_for_openssl = _mod.extract_for_openssl


def _assert_sample_pair_valid_and_tampered(sample_dir: Path) -> None:
    env_path = sample_dir / "envelope.json"
    tampered_path = sample_dir / "tampered_envelope.json"
    pem_path = sample_dir / "public_key.pem"
    content_path = sample_dir / "content.json"

    assert env_path.is_file()
    assert tampered_path.is_file()
    assert pem_path.is_file()
    assert content_path.is_file()

    pub_key = load_public_key(pem_path.read_bytes())
    env = Envelope.loads(env_path.read_text(encoding="utf-8"))
    tampered = Envelope.loads(tampered_path.read_text(encoding="utf-8"))

    # Valid sample verifies and passes all bindings
    statement = verify_signature(env, pub_key)
    assert statement["subject"][0]["name"] == f"appconfig://{SAMPLE_APP}/{SAMPLE_PROFILE}/{SAMPLE_VERSION}"
    content_bytes = content_path.read_bytes()
    assert statement["subject"][0]["digest"]["sha256"] == sha256_hex(content_bytes)

    issued = datetime.strptime(statement["predicate"]["timeVerified"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    )
    predicate = check_bindings(
        statement,
        Expected(
            app=SAMPLE_APP,
            profile=SAMPLE_PROFILE,
            version=SAMPLE_VERSION,
            content_sha256=sha256_hex(content_bytes),
            env_id=SAMPLE_ENV["id"],
            env_name=SAMPLE_ENV["name"],
            policy_digest=SAMPLE_POLICY["digest"],
            baseline_version=SAMPLE_BASELINE["version"],
            snapshot_digest=SAMPLE_BASELINE["snapshotDigest"],
            now=issued + timedelta(minutes=5),
        ),
    )
    assert predicate["environment"]["name"] == "prod"
    assert predicate["deployment"]["strategyId"] == SAMPLE_STRATEGY
    assert predicate["purpose"] == "repair"
    assert predicate["verificationResult"] == "PASS"

    # Tampered sample changes exactly one byte of the payload and fails signature verification
    assert len(env.payload) == len(tampered.payload)
    diff_bytes = sum(a != b for a, b in zip(env.payload, tampered.payload, strict=True))
    assert diff_bytes == 1
    assert tampered.signatures == env.signatures

    with pytest.raises(Refused) as exc_info:
        verify_signature(tampered, pub_key)
    assert exc_info.value.check == 2


def test_committed_sample_verifies_and_tampered_fails():
    _assert_sample_pair_valid_and_tampered(SAMPLE_DIR)


def test_export_sample_to_tmp_dir(tmp_path):
    signer = LocalSigner(keyid="tmp-key")
    fixed_now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
    info = export_sample(tmp_path, signer=signer, now=fixed_now, ttl=timedelta(hours=24))
    assert info["subject"] == "appconfig://chillar-pay/risk-features/43"
    _assert_sample_pair_valid_and_tampered(tmp_path)


def test_extract_for_openssl_writes_pae_and_der(tmp_path):
    pae_path, sig_path = extract_for_openssl(SAMPLE_DIR / "envelope.json", tmp_path)
    env = Envelope.loads((SAMPLE_DIR / "envelope.json").read_text(encoding="utf-8"))
    assert pae_path.read_bytes() == pae(PAYLOAD_TYPE, env.payload)
    assert sig_path.read_bytes() == base64.b64decode(env.signatures[0]["sig"])

    if shutil.which("openssl"):
        res = subprocess.run(
            [
                "openssl", "dgst", "-sha256",
                "-verify", str(SAMPLE_DIR / "public_key.pem"),
                "-signature", str(sig_path),
                str(pae_path),
            ],
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0
        assert "Verified OK" in res.stdout

        t_pae, t_sig = extract_for_openssl(SAMPLE_DIR / "tampered_envelope.json", tmp_path / "tampered")
        bad = subprocess.run(
            [
                "openssl", "dgst", "-sha256",
                "-verify", str(SAMPLE_DIR / "public_key.pem"),
                "-signature", str(t_sig),
                str(t_pae),
            ],
            capture_output=True,
            text=True,
        )
        assert bad.returncode != 0


def test_verify_page_static_safety():
    verify_dir = SAMPLE_DIR.parent
    html = (verify_dir / "index.html").read_text(encoding="utf-8")
    js = (verify_dir / "verify.js").read_text(encoding="utf-8")
    css = (verify_dir / "verify.css").read_text(encoding="utf-8")

    for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert forbidden not in js
    assert "http://" not in html and "https://" not in html
    assert "@import" not in css


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_webcrypto_der_to_p1363_and_sample_verification():
    verify_js = (SAMPLE_DIR.parent / "verify.js").as_posix()
    sample_dir = SAMPLE_DIR.as_posix()
    script = f"""
const fs = require("fs");
const vm = require("vm");
const noop = () => ({{}});
const fakeEl = () => ({{
  value: "", textContent: "", hidden: false, className: "",
  append: noop, replaceChildren: noop, addEventListener: noop, setAttribute: noop,
}});
const sandbox = {{
  location: {{ protocol: "http:" }},
  document: {{ getElementById: () => fakeEl(), createElement: () => fakeEl(), createTextNode: (t) => t, head: {{ append: noop }} }},
  window: {{}},
  crypto: globalThis.crypto,
  TextEncoder, TextDecoder, atob, Uint8Array, Array, JSON, Date, Number, Error, Promise,
}};
vm.runInNewContext(fs.readFileSync({verify_js!r}, "utf8"), sandbox);
const api = sandbox.window.kasautiVerify;

(async () => {{
  const pem = fs.readFileSync("{sample_dir}/public_key.pem", "utf8");
  const env = JSON.parse(fs.readFileSync("{sample_dir}/envelope.json", "utf8"));
  const tampered = JSON.parse(fs.readFileSync("{sample_dir}/tampered_envelope.json", "utf8"));
  const key = await api.importSpkiPem(pem);

  const okPae = api.buildDssePae(env.payloadType, api.decodeBase64(env.payload));
  const okSig = api.derToP1363(api.decodeBase64(env.signatures[0].sig));
  if (okSig.length !== 64) throw new Error("P1363 must be 64 bytes");
  if (!(await crypto.subtle.verify({{ name: "ECDSA", hash: "SHA-256" }}, key, okSig, okPae))) {{
    throw new Error("Valid sample failed WebCrypto verification");
  }}

  const badPae = api.buildDssePae(tampered.payloadType, api.decodeBase64(tampered.payload));
  const badSig = api.derToP1363(api.decodeBase64(tampered.signatures[0].sig));
  if (await crypto.subtle.verify({{ name: "ECDSA", hash: "SHA-256" }}, key, badSig, badPae)) {{
    throw new Error("Tampered sample unexpectedly verified");
  }}

  // Check 31-byte r (left-padded) and 33-byte 0x00-prefixed s (sign-byte stripped) DER -> P1363
  const r31 = new Uint8Array(31).fill(0x11);
  const s33 = new Uint8Array(33);
  s33[0] = 0x00;
  s33[1] = 0x80;
  s33.fill(0x22, 2);
  const der = new Uint8Array([0x30, 2 + 31 + 2 + 33, 0x02, 31, ...r31, 0x02, 33, ...s33]);
  const p1363 = api.derToP1363(der);
  if (p1363.length !== 64 || p1363[0] !== 0x00 || p1363[1] !== 0x11 || p1363[32] !== 0x80 || p1363[33] !== 0x22) {{
    throw new Error("Unexpected P1363 padding/stripping");
  }}
}})().catch((err) => {{ console.error(err); process.exit(1); }});
"""
    res = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr

