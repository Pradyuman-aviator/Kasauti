"use strict";

const PAYLOAD_TYPE = "application/vnd.in-toto+json";
const STATEMENT_TYPE = "https://in-toto.io/Statement/v1";
const PREDICATE_TYPE =
  "https://github.com/Pradyuman-aviator/Kasauti/spec/predicate/config-verification/v0.1";

const isFileProtocol = location.protocol === "file:";
const byId = id => document.getElementById(id);

let lastSubjectSha256 = null;
let offlineSamplesPromise = null;

function decodeBase64(input) {
  const cleaned = String(input || "")
    .replace(/\s+/g, "")
    .replace(/-/g, "+")
    .replace(/_/g, "/");
  if (!cleaned) {
    throw new Error("Base64 value is empty");
  }
  const pad = cleaned.length % 4;
  const padded = pad === 0 ? cleaned : cleaned + "=".repeat(4 - pad);
  if (!/^[A-Za-z0-9+/]*={0,2}$/.test(padded)) {
    throw new Error("Invalid base64 characters");
  }
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

function bytesToHex(bytes) {
  return Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
}

function buildDssePae(payloadType, payloadBytes) {
  const encoder = new TextEncoder();
  const typeBytes = encoder.encode(payloadType);
  const head = encoder.encode(`DSSEv1 ${typeBytes.byteLength} `);
  const mid = encoder.encode(` ${payloadBytes.byteLength} `);
  const out = new Uint8Array(
    head.byteLength + typeBytes.byteLength + mid.byteLength + payloadBytes.byteLength,
  );
  let offset = 0;
  out.set(head, offset);
  offset += head.byteLength;
  out.set(typeBytes, offset);
  offset += typeBytes.byteLength;
  out.set(mid, offset);
  offset += mid.byteLength;
  out.set(payloadBytes, offset);
  return out;
}

function readAsn1Length(bytes, offset) {
  if (offset >= bytes.length) {
    throw new Error("Truncated ASN.1 length");
  }
  const first = bytes[offset];
  if ((first & 0x80) === 0) {
    return { length: first, next: offset + 1 };
  }
  const numBytes = first & 0x7f;
  if (numBytes === 0 || numBytes > 4 || offset + 1 + numBytes > bytes.length) {
    throw new Error("Invalid ASN.1 length encoding");
  }
  let length = 0;
  for (let i = 0; i < numBytes; i += 1) {
    length = (length << 8) | bytes[offset + 1 + i];
  }
  return { length, next: offset + 1 + numBytes };
}

function readDerInteger(bytes, offset) {
  if (offset >= bytes.length || bytes[offset] !== 0x02) {
    throw new Error("Expected ASN.1 INTEGER tag (0x02)");
  }
  const { length, next } = readAsn1Length(bytes, offset + 1);
  const end = next + length;
  if (length === 0 || end > bytes.length) {
    throw new Error("Invalid ASN.1 INTEGER length");
  }
  const slice = bytes.subarray(next, end);
  if (slice[0] & 0x80) {
    throw new Error("ECDSA coordinate cannot be negative");
  }
  if (slice.length > 1 && slice[0] === 0x00 && (slice[1] & 0x80) === 0) {
    throw new Error("Non-canonical ASN.1 INTEGER padding");
  }
  const unsigned = slice[0] === 0x00 ? slice.subarray(1) : slice;
  if (unsigned.length === 0 || unsigned.length > 32) {
    throw new Error(`ECDSA P-256 coordinate length out of range: ${unsigned.length}`);
  }
  return { value: unsigned, next: end };
}

function derToP1363(der) {
  if (!(der instanceof Uint8Array) || der.length < 8 || der[0] !== 0x30) {
    throw new Error("Expected ASN.1 SEQUENCE (0x30) for DER signature");
  }
  const seq = readAsn1Length(der, 1);
  const seqEnd = seq.next + seq.length;
  if (seqEnd !== der.length) {
    throw new Error("DER signature length mismatch");
  }
  const r = readDerInteger(der, seq.next);
  const s = readDerInteger(der, r.next);
  if (s.next !== seqEnd) {
    throw new Error("Unexpected trailing fields in DER signature");
  }
  const out = new Uint8Array(64);
  out.set(r.value, 32 - r.value.length);
  out.set(s.value, 64 - s.value.length);
  return out;
}

async function importSpkiPem(pemText) {
  const match = pemText.match(/-----BEGIN PUBLIC KEY-----([\s\S]*?)-----END PUBLIC KEY-----/);
  if (!match) {
    throw new Error("Expected SPKI PEM public key (-----BEGIN PUBLIC KEY-----)");
  }
  const spkiBytes = decodeBase64(match[1]);
  return crypto.subtle.importKey(
    "spki",
    spkiBytes,
    { name: "ECDSA", namedCurve: "P-256" },
    false,
    ["verify"],
  );
}

function setBanner(state, mark, heading, detail) {
  const banner = byId("status-banner");
  banner.className = `status-banner ${state}`;
  byId("status-mark").textContent = mark;
  byId("result-heading").textContent = heading;
  byId("status-detail").textContent = detail;
}

function makeCode(text) {
  const code = document.createElement("code");
  code.textContent = text;
  return code;
}

function makeBadge(label, variant) {
  const span = document.createElement("span");
  span.className = `badge ${variant}`;
  span.textContent = label;
  return span;
}

function formatDuration(ms) {
  const absSec = Math.floor(Math.abs(ms) / 1000);
  const days = Math.floor(absSec / 86400);
  const hours = Math.floor((absSec % 86400) / 3600);
  const mins = Math.floor((absSec % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${mins}m`;
  return `${Math.max(1, mins)}m`;
}

function renderCryptoMeta(items) {
  const meta = byId("crypto-meta");
  const container = byId("crypto-details");
  if (!items.length) {
    meta.replaceChildren();
    container.hidden = true;
    return;
  }
  const nodes = items.map(([label, value]) => {
    const wrap = document.createElement("div");
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value;
    wrap.append(dt, dd);
    return wrap;
  });
  meta.replaceChildren(...nodes);
  container.hidden = false;
}

function addBindingRow(tbody, label, ...valueNodes) {
  const tr = document.createElement("tr");
  const th = document.createElement("th");
  th.scope = "row";
  th.textContent = label;
  const td = document.createElement("td");
  td.append(...valueNodes);
  tr.append(th, td);
  tbody.append(tr);
}

function renderStatementAndBindings(statement) {
  const bindingsPanel = byId("bindings-panel");
  const statementPanel = byId("statement-panel");
  const tbody = byId("bindings-body");
  tbody.replaceChildren();

  if (!statement || typeof statement !== "object") {
    lastSubjectSha256 = null;
    bindingsPanel.hidden = true;
    statementPanel.hidden = true;
    return;
  }

  const subject = Array.isArray(statement.subject) && statement.subject[0] ? statement.subject[0] : {};
  const predicate = statement.predicate && typeof statement.predicate === "object" ? statement.predicate : {};
  const env = predicate.environment || {};
  const policy = predicate.policy || {};
  const baseline = predicate.baseline || {};
  const deployment = predicate.deployment || {};

  const subjectSha = subject.digest?.sha256 || "";
  lastSubjectSha256 = subjectSha || null;

  const now = new Date();
  byId("checked-at").textContent = `Checked against ${now.toISOString().replace(/\.\d{3}Z$/, "Z")}`;

  addBindingRow(tbody, "Subject name", makeCode(subject.name || "—"));
  addBindingRow(tbody, "Subject SHA-256", makeCode(subjectSha || "—"));

  const envLabel = env.name && env.id ? `${env.name} (${env.id})` : (env.name || env.id || "—");
  addBindingRow(tbody, "Environment", document.createTextNode(envLabel));

  const policyNodes = [makeCode(policy.digest || "—")];
  if (policy.id) {
    policyNodes.push(document.createTextNode(` (${policy.id})`));
  }
  addBindingRow(tbody, "Policy digest", ...policyNodes);

  const baselineText = baseline.version !== undefined ? `v${baseline.version}` : "—";
  const baselineNodes = [document.createTextNode(baselineText)];
  if (baseline.snapshotDigest) {
    baselineNodes.push(document.createTextNode(" · snapshot "), makeCode(baseline.snapshotDigest));
  }
  addBindingRow(tbody, "Baseline", ...baselineNodes);

  addBindingRow(tbody, "Deployment strategy", makeCode(deployment.strategyId || "—"));
  addBindingRow(tbody, "Strategy digest", makeCode(deployment.strategyDigest || "—"));

  const verdict = String(predicate.verificationResult || "UNKNOWN");
  addBindingRow(tbody, "Verdict", makeBadge(verdict, verdict));
  addBindingRow(tbody, "Purpose", makeCode(predicate.purpose || "—"));
  addBindingRow(tbody, "Issued", makeCode(predicate.timeVerified || "—"));
  addBindingRow(tbody, "Expires", makeCode(predicate.expiresAt || "—"));

  const expiresMs = predicate.expiresAt ? Date.parse(predicate.expiresAt) : Number.NaN;
  if (Number.isNaN(expiresMs)) {
    addBindingRow(tbody, "Expired?", makeBadge("UNKNOWN", "warn"));
  } else if (now.getTime() > expiresMs) {
    addBindingRow(
      tbody,
      "Expired?",
      makeBadge(`EXPIRED (${formatDuration(now.getTime() - expiresMs)} ago)`, "invalid"),
    );
  } else {
    addBindingRow(
      tbody,
      "Expired?",
      makeBadge(`NO (valid for ${formatDuration(expiresMs - now.getTime())})`, "valid"),
    );
  }

  bindingsPanel.hidden = false;
  byId("statement-types").textContent = statement.predicateType || "";
  byId("statement-json").textContent = JSON.stringify(statement, null, 2);
  statementPanel.hidden = false;
}

async function checkContentHash() {
  const raw = byId("content-input").value;
  const statusEl = byId("content-status");
  const badgeEl = byId("content-badge");
  const hashEl = byId("content-hash");
  if (!raw) {
    statusEl.hidden = true;
    return;
  }
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw));
  const hex = bytesToHex(new Uint8Array(digest));
  hashEl.textContent = hex;
  if (!lastSubjectSha256) {
    badgeEl.className = "badge warn";
    badgeEl.textContent = "Computed SHA-256 (verify an attestation to compare)";
  } else if (hex === lastSubjectSha256.toLowerCase()) {
    badgeEl.className = "badge valid";
    badgeEl.textContent = "Matches subject sha256";
  } else {
    badgeEl.className = "badge invalid";
    badgeEl.textContent = "Does not match subject sha256";
  }
  statusEl.hidden = false;
}

async function verifyCurrent() {
  const envText = byId("envelope-input").value.trim();
  const pemText = byId("pem-input").value.trim();

  if (!envText && !pemText) {
    setBanner("pending", "?", "Ready to verify", "Load a sample or paste a DSSE envelope and PEM public key.");
    renderCryptoMeta([]);
    renderStatementAndBindings(null);
    await checkContentHash();
    return;
  }

  let envelope;
  let payloadBytes = null;
  let statement = null;
  let payloadError = null;

  try {
    envelope = JSON.parse(envText);
    if (!envelope || typeof envelope !== "object") {
      throw new Error("Envelope JSON must be an object");
    }
    if (typeof envelope.payloadType !== "string" || typeof envelope.payload !== "string") {
      throw new Error("Envelope must contain string payloadType and base64 payload");
    }
    payloadBytes = decodeBase64(envelope.payload);
    const decodedText = new TextDecoder("utf-8", { fatal: true }).decode(payloadBytes);
    statement = JSON.parse(decodedText);
  } catch (err) {
    payloadError = err instanceof Error ? err.message : String(err);
  }

  renderStatementAndBindings(statement);
  await checkContentHash();

  if (payloadError) {
    setBanner("invalid", "✗", "✗ INVALID", `Could not decode DSSE envelope: ${payloadError}`);
    renderCryptoMeta([]);
    return;
  }

  if (!pemText) {
    setBanner("invalid", "✗", "✗ INVALID", "Public key PEM is required.");
    renderCryptoMeta([]);
    return;
  }

  try {
    const publicKey = await importSpkiPem(pemText);
    const paeBytes = buildDssePae(envelope.payloadType, payloadBytes);
    const signatures = Array.isArray(envelope.signatures) ? envelope.signatures : [];
    if (!signatures.length) {
      throw new Error("Envelope contains no signatures");
    }

    let matchedSig = null;
    let lastSigSummary = null;
    for (const entry of signatures) {
      if (!entry || typeof entry.sig !== "string") continue;
      const derBytes = decodeBase64(entry.sig);
      const p1363Sig = derToP1363(derBytes);
      lastSigSummary = { keyid: entry.keyid || "—", derBytes: derBytes.byteLength, p1363Bytes: p1363Sig.byteLength };
      const verified = await crypto.subtle.verify(
        { name: "ECDSA", hash: "SHA-256" },
        publicKey,
        p1363Sig,
        paeBytes,
      );
      if (verified) {
        matchedSig = lastSigSummary;
        break;
      }
    }

    const meta = [
      ["Payload type", envelope.payloadType],
      ["PAE size", `${paeBytes.byteLength} bytes`],
      ["Signature keyid", (matchedSig || lastSigSummary)?.keyid || "—"],
      [
        "DER → P1363",
        matchedSig || lastSigSummary
          ? `${(matchedSig || lastSigSummary).derBytes} B → ${(matchedSig || lastSigSummary).p1363Bytes} B (r‖s)`
          : "—",
      ],
    ];
    renderCryptoMeta(meta);

    if (!matchedSig) {
      setBanner(
        "invalid",
        "✗",
        "✗ INVALID",
        "ECDSA P-256 signature verification failed: payload or signature does not match the public key.",
      );
      return;
    }

    if (envelope.payloadType !== PAYLOAD_TYPE) {
      setBanner("invalid", "✗", "✗ INVALID", `Unexpected payloadType: ${envelope.payloadType}`);
      return;
    }

    if (statement._type !== STATEMENT_TYPE || statement.predicateType !== PREDICATE_TYPE) {
      setBanner(
        "invalid",
        "✗",
        "✗ INVALID",
        "Signature verified, but statement is not a Kasauti config-verification v0.1 statement.",
      );
      return;
    }

    setBanner(
      "valid",
      "✓",
      "✓ VALID",
      `Verified ECDSA P-256 signature over DSSEv1 PAE (${paeBytes.byteLength} bytes) locally via WebCrypto.`,
    );
  } catch (err) {
    renderCryptoMeta([]);
    setBanner("invalid", "✗", "✗ INVALID", err instanceof Error ? err.message : String(err));
  }
}

function loadOfflineSamples() {
  if (!offlineSamplesPromise) {
    offlineSamplesPromise = new Promise((resolve, reject) => {
      if (window.verifySamples) {
        resolve(window.verifySamples);
        return;
      }
      const script = document.createElement("script");
      script.src = "sample/samples.js";
      script.onload = () => resolve(window.verifySamples);
      script.onerror = () => reject(new Error("Could not load sample/samples.js"));
      document.head.append(script);
    });
  }
  return offlineSamplesPromise;
}

async function fetchText(path) {
  const res = await fetch(path);
  if (!res.ok) {
    throw new Error(`Failed to fetch ${path}: HTTP ${res.status}`);
  }
  return res.text();
}

async function getSampleBundle() {
  if (isFileProtocol) {
    return loadOfflineSamples();
  }
  const [envelope, tamperedEnvelope, publicKey, content] = await Promise.all([
    fetchText("sample/envelope.json"),
    fetchText("sample/tampered_envelope.json"),
    fetchText("sample/public_key.pem"),
    fetchText("sample/content.json"),
  ]);
  return { envelope, tamperedEnvelope, publicKey, content };
}

async function loadSample(tampered) {
  try {
    const bundle = await getSampleBundle();
    byId("envelope-input").value = tampered ? bundle.tamperedEnvelope : bundle.envelope;
    byId("pem-input").value = bundle.publicKey;
    await verifyCurrent();
  } catch (err) {
    setBanner("invalid", "✗", "✗ INVALID", err instanceof Error ? err.message : String(err));
  }
}

async function loadSampleContent() {
  try {
    const bundle = await getSampleBundle();
    byId("content-input").value = bundle.content;
    await checkContentHash();
  } catch (err) {
    setBanner("invalid", "✗", "✗ INVALID", err instanceof Error ? err.message : String(err));
  }
}

function clearAll() {
  byId("envelope-input").value = "";
  byId("pem-input").value = "";
  byId("content-input").value = "";
  verifyCurrent();
}

byId("load-sample").addEventListener("click", () => loadSample(false));
byId("load-tampered").addEventListener("click", () => loadSample(true));
byId("load-content").addEventListener("click", loadSampleContent);
byId("verify-btn").addEventListener("click", verifyCurrent);
byId("clear-btn").addEventListener("click", clearAll);
byId("envelope-input").addEventListener("input", verifyCurrent);
byId("pem-input").addEventListener("input", verifyCurrent);
byId("content-input").addEventListener("input", checkContentHash);

// Export cryptographic helpers cleanly for test harnesses without globals pollution
window.kasautiVerify = {
  buildDssePae,
  decodeBase64,
  derToP1363,
  importSpkiPem,
  verifyCurrent,
};
