# Attestation verifier

Run `bun run --cwd apps/kasauti dev` from the repository root and open [Attestation verifier](http://localhost:3000/verify/). Verification runs in the browser. The sample buttons request the fixtures from this directory.

For disconnected use, select **Download offline verifier** and open the downloaded HTML file. The dev and build scripts bundle the same React form, WebCrypto helpers and sample bytes into that single file. Restart the dev command after changing fixtures to rebuild the download.

## What the browser checks

1. Decodes the base64 `payload` from the DSSE envelope and rebuilds the DSSEv1 Pre-Authentication Encoding (`DSSEv1 SP len(type) SP type SP len(body) SP body` using UTF-8 byte lengths).
2. Imports the SPKI PEM public key with `crypto.subtle.importKey("spki", ..., { name: "ECDSA", namedCurve: "P-256" }, ...)`.
3. Converts the base64 signature from ASN.1 DER (what AWS KMS and `LocalSigner` emit) into IEEE P1363 raw 64-byte `r‖s` format (left-padding coordinates shorter than 32 bytes and stripping any leading `0x00` sign byte).
4. Verifies the signature via `crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, key, sig, pae)`.
5. Decodes the in-toto statement, displays all bindings, checks `expiresAt` against the current browser time, and (optionally) computes the SHA-256 of pasted AppConfig JSON content against `subject[0].digest.sha256`.

## Cross-checking with OpenSSL

Use `extract_openssl.py` to write `pae.bin` and `sig.der` from any DSSE envelope, then verify directly with OpenSSL:

```sh
cd apps/kasauti/public/verify
python extract_openssl.py sample/envelope.json
openssl dgst -sha256 -verify sample/public_key.pem -signature sig.der pae.bin
```

Expected output for `sample/envelope.json`:

```text
Verified OK
```

To confirm that tampering is detected by OpenSSL as well:

```sh
python extract_openssl.py sample/tampered_envelope.json
openssl dgst -sha256 -verify sample/public_key.pem -signature sig.der pae.bin
```

Expected output:

```text
Verification Failure
```
