# Verify-it-yourself attestation page

A zero-dependency static WebCrypto verifier for Kasauti DSSE attestations. Everything runs locally in your browser—no build step, no framework, no external CDN, and no network call for pasted attestations.

## Running locally

From `web/`:

```sh
python -m http.server
```

Then open [http://localhost:8000/verify/](http://localhost:8000/verify/).
You can also open `web/public/verify/index.html` directly over `file://`; when opened from disk, **Load sample** and **Load tampered sample** read `sample/samples.js`.

## Regenerating the sample files

From the repository root:

```sh
python tools/export_sample_attestation.py
```

This writes:

- `web/public/verify/sample/envelope.json` — DSSE envelope signed with ECDSA P-256 (`LocalSigner`, `build_statement`, `sign_statement`) for `appconfig://chillar-pay/risk-features/43`, env `prod`, strategy `lin20-5m`, purpose `repair`, verdict `PASS`.
- `web/public/verify/sample/public_key.pem` — corresponding SPKI PEM public key.
- `web/public/verify/sample/tampered_envelope.json` — copy of `envelope.json` with one byte of the decoded payload changed (`PASS` → `PASs`).
- `web/public/verify/sample/content.json` — exact config bytes whose SHA-256 matches `subject[0].digest.sha256`.
- `web/public/verify/sample/samples.js` — offline bundle for `file://` usage.

## What the browser checks

1. Decodes the base64 `payload` from the DSSE envelope and rebuilds the DSSEv1 Pre-Authentication Encoding (`DSSEv1 SP len(type) SP type SP len(body) SP body` using UTF-8 byte lengths).
2. Imports the SPKI PEM public key with `crypto.subtle.importKey("spki", ..., { name: "ECDSA", namedCurve: "P-256" }, ...)`.
3. Converts the base64 signature from ASN.1 DER (what AWS KMS and `LocalSigner` emit) into IEEE P1363 raw 64-byte `r‖s` format (left-padding coordinates shorter than 32 bytes and stripping any leading `0x00` sign byte).
4. Verifies the signature via `crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, key, sig, pae)`.
5. Decodes the in-toto statement, displays all bindings, checks `expiresAt` against the current browser time, and (optionally) computes the SHA-256 of pasted AppConfig JSON content against `subject[0].digest.sha256`.

## Cross-checking with OpenSSL

Use `extract_openssl.py` to write `pae.bin` and `sig.der` from any DSSE envelope, then verify directly with OpenSSL:

```sh
cd web/verify
python extract_openssl.py ../public/verify/sample/envelope.json
openssl dgst -sha256 -verify ../public/verify/sample/public_key.pem -signature sig.der pae.bin
```

Expected output for the signed sample:

```text
Verified OK
```

To confirm that tampering is detected by OpenSSL as well:

```sh
python extract_openssl.py ../public/verify/sample/tampered_envelope.json
openssl dgst -sha256 -verify ../public/verify/sample/public_key.pem -signature sig.der pae.bin
```

Expected output:

```text
Verification Failure
```
