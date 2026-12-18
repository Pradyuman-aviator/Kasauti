const PAYLOAD_TYPE = "application/vnd.in-toto+json"
const STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
const PREDICATE_TYPE =
  "https://github.com/Pradyuman-aviator/Kasauti/spec/predicate/config-verification/v0.1"

export function decodeBase64(input: string) {
  const cleaned = String(input || "")
    .replace(/\s+/g, "")
    .replace(/-/g, "+")
    .replace(/_/g, "/")
  if (!cleaned) {
    throw new Error("Base64 value is empty")
  }
  const pad = cleaned.length % 4
  const padded = pad === 0 ? cleaned : cleaned + "=".repeat(4 - pad)
  if (!/^[A-Za-z0-9+/]*={0,2}$/.test(padded)) {
    throw new Error("Invalid base64 characters")
  }
  const binary = atob(padded)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i)
  }
  return bytes
}

export function bytesToHex(bytes: Uint8Array) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")
}

export function buildDssePae(payloadType: string, payloadBytes: Uint8Array) {
  const encoder = new TextEncoder()
  const typeBytes = encoder.encode(payloadType)
  const head = encoder.encode(`DSSEv1 ${typeBytes.byteLength} `)
  const mid = encoder.encode(` ${payloadBytes.byteLength} `)
  const out = new Uint8Array(
    head.byteLength +
      typeBytes.byteLength +
      mid.byteLength +
      payloadBytes.byteLength
  )
  let offset = 0
  out.set(head, offset)
  offset += head.byteLength
  out.set(typeBytes, offset)
  offset += typeBytes.byteLength
  out.set(mid, offset)
  offset += mid.byteLength
  out.set(payloadBytes, offset)
  return out
}

function readAsn1Length(bytes: Uint8Array, offset: number) {
  if (offset >= bytes.length) {
    throw new Error("Truncated ASN.1 length")
  }
  const first = bytes[offset]
  if ((first & 0x80) === 0) {
    return { length: first, next: offset + 1 }
  }
  const numBytes = first & 0x7f
  if (numBytes === 0 || numBytes > 4 || offset + 1 + numBytes > bytes.length) {
    throw new Error("Invalid ASN.1 length encoding")
  }
  let length = 0
  for (let i = 0; i < numBytes; i += 1) {
    length = (length << 8) | bytes[offset + 1 + i]
  }
  return { length, next: offset + 1 + numBytes }
}

function readDerInteger(bytes: Uint8Array, offset: number) {
  if (offset >= bytes.length || bytes[offset] !== 0x02) {
    throw new Error("Expected ASN.1 INTEGER tag (0x02)")
  }
  const { length, next } = readAsn1Length(bytes, offset + 1)
  const end = next + length
  if (length === 0 || end > bytes.length) {
    throw new Error("Invalid ASN.1 INTEGER length")
  }
  const slice = bytes.subarray(next, end)
  if (slice[0] & 0x80) {
    throw new Error("ECDSA coordinate cannot be negative")
  }
  if (slice.length > 1 && slice[0] === 0x00 && (slice[1] & 0x80) === 0) {
    throw new Error("Non-canonical ASN.1 INTEGER padding")
  }
  const unsigned = slice[0] === 0x00 ? slice.subarray(1) : slice
  if (unsigned.length === 0 || unsigned.length > 32) {
    throw new Error(
      `ECDSA P-256 coordinate length out of range: ${unsigned.length}`
    )
  }
  return { value: unsigned, next: end }
}

export function derToP1363(der: Uint8Array) {
  if (!(der instanceof Uint8Array) || der.length < 8 || der[0] !== 0x30) {
    throw new Error("Expected ASN.1 SEQUENCE (0x30) for DER signature")
  }
  const seq = readAsn1Length(der, 1)
  const seqEnd = seq.next + seq.length
  if (seqEnd !== der.length) {
    throw new Error("DER signature length mismatch")
  }
  const r = readDerInteger(der, seq.next)
  const s = readDerInteger(der, r.next)
  if (s.next !== seqEnd) {
    throw new Error("Unexpected trailing fields in DER signature")
  }
  const out = new Uint8Array(64)
  out.set(r.value, 32 - r.value.length)
  out.set(s.value, 64 - s.value.length)
  return out
}

export async function importSpkiPem(pemText: string) {
  const match = pemText.match(
    /-----BEGIN PUBLIC KEY-----([\s\S]*?)-----END PUBLIC KEY-----/
  )
  if (!match) {
    throw new Error("Expected SPKI PEM public key (-----BEGIN PUBLIC KEY-----)")
  }
  const spkiBytes = decodeBase64(match[1])
  return crypto.subtle.importKey(
    "spki",
    spkiBytes,
    { name: "ECDSA", namedCurve: "P-256" },
    false,
    ["verify"]
  )
}

export async function verifyEnvelope(raw: string, pem: string) {
  if (!globalThis.crypto?.subtle)
    throw new Error("WebCrypto requires HTTPS or localhost.")
  const envelope = JSON.parse(raw)
  if (
    typeof envelope?.payloadType !== "string" ||
    typeof envelope.payload !== "string"
  )
    throw new Error("Expected a DSSE envelope with payload and payloadType.")
  const bytes = decodeBase64(envelope.payload)
  const statement = JSON.parse(
    new TextDecoder("utf-8", { fatal: true }).decode(bytes)
  )
  const pae = buildDssePae(envelope.payloadType, bytes)
  const key = await importSpkiPem(pem)
  if (!Array.isArray(envelope.signatures) || !envelope.signatures.length)
    throw new Error("Envelope contains no signatures.")
  let match: string | null = null
  for (const item of envelope.signatures) {
    if (typeof item?.sig !== "string") continue
    const signature = derToP1363(decodeBase64(item.sig))
    if (
      await crypto.subtle.verify(
        { name: "ECDSA", hash: "SHA-256" },
        key,
        signature,
        pae
      )
    ) {
      match = String(item.keyid ?? "Unknown key ID")
      break
    }
  }
  const expected =
    envelope.payloadType === PAYLOAD_TYPE &&
    statement?._type === STATEMENT_TYPE &&
    statement?.predicateType === PREDICATE_TYPE
  const subject = statement?.subject?.[0],
    p = statement?.predicate
  const sha = String(subject?.digest?.sha256 ?? "")
  const expires = Date.parse(p?.expiresAt)
  const bindings = {
    Subject: subject?.name,
    "SHA-256": sha,
    Environment: p?.environment?.name,
    "Environment ID": p?.environment?.id,
    Policy: p?.policy?.id,
    "Policy digest": p?.policy?.digest,
    "Baseline version": p?.baseline?.version,
    Snapshot: p?.baseline?.snapshotDigest,
    Strategy: p?.deployment?.strategyId,
    "Strategy digest": p?.deployment?.strategyDigest,
    Verdict: p?.verificationResult,
    Purpose: p?.purpose,
    Issued: p?.timeVerified,
    Expires: p?.expiresAt,
  }
  return {
    match,
    expected,
    sha,
    bindings,
    expires,
    checkedAt: Date.now(),
    bytes: pae.length,
    statement: JSON.stringify(statement, null, 2),
  }
}
