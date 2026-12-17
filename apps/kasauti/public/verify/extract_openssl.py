"""Extract ``pae.bin`` and ``sig.der`` from a DSSE envelope for OpenSSL verification."""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path


def extract_for_openssl(
    envelope_path: Path,
    out_dir: Path,
    *,
    sig_index: int = 0,
) -> tuple[Path, Path]:
    """Rebuild DSSEv1 PAE bytes and extract the DER signature bytes to disk."""
    envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
    payload_type = envelope["payloadType"]
    payload_bytes = base64.b64decode(envelope["payload"])
    type_bytes = payload_type.encode("utf-8")
    pae_bytes = b"DSSEv1 %d %s %d %s" % (len(type_bytes), type_bytes, len(payload_bytes), payload_bytes)

    signatures = envelope.get("signatures") or []
    if not (0 <= sig_index < len(signatures)):
        raise IndexError(f"sig_index {sig_index} out of range for {len(signatures)} signature(s)")
    sig_der = base64.b64decode(signatures[sig_index]["sig"])

    out_dir.mkdir(parents=True, exist_ok=True)
    pae_path = out_dir / "pae.bin"
    sig_path = out_dir / "sig.der"
    pae_path.write_bytes(pae_bytes)
    sig_path.write_bytes(sig_der)
    return pae_path, sig_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write pae.bin and sig.der from a DSSE envelope for OpenSSL verification."
    )
    parser.add_argument(
        "envelope",
        nargs="?",
        type=Path,
        default=Path(__file__).parent / "sample" / "envelope.json",
        help="Path to DSSE envelope JSON (default: sample/envelope.json)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("."),
        help="Directory where pae.bin and sig.der are written (default: current directory)",
    )
    parser.add_argument(
        "--sig-index",
        type=int,
        default=0,
        help="Index of signature in envelope.signatures (default: 0)",
    )
    args = parser.parse_args(argv)
    pae_path, sig_path = extract_for_openssl(args.envelope, args.out_dir, sig_index=args.sig_index)
    print(f"Wrote {pae_path} ({pae_path.stat().st_size} bytes) and {sig_path} ({sig_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
