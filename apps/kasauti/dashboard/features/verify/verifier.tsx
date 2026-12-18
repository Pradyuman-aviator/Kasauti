"use client"
import { useRef, useState } from "react"
import { Button } from "@/dashboard-ui/button"
import { Copy, CodeField } from "../tool-fields"
import { bytesToHex, verifyEnvelope } from "./crypto"

type Result = Awaited<ReturnType<typeof verifyEnvelope>>
type Samples = Record<string, string>
async function sample(name: string) {
  const offline = (window as Window & { offlineSamples?: Samples })
    .offlineSamples
  if (offline) return offline[name]
  const res = await fetch("/verify/sample/" + name)
  if (!res.ok) throw new Error("Could not load the sample.")
  return res.text()
}

export default function Verifier() {
  const [envelope, setEnvelope] = useState(""),
    [pem, setPem] = useState(""),
    [content, setContent] = useState("")
  const [result, setResult] = useState<Result | null>(null),
    [hash, setHash] = useState("")
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false)
  const revision = useRef(0),
    contentRevision = useRef(0)
  function reset() {
    revision.current++
    setResult(null)
    setError("")
    setBusy(false)
  }
  function editContent(value: string) {
    contentRevision.current++
    setContent(value)
    setHash("")
  }
  async function verify(fixture?: string) {
    reset()
    const id = revision.current
    setBusy(true)
    try {
      const [raw, key] = fixture
        ? await Promise.all([sample(fixture), sample("public_key.pem")])
        : [envelope, pem]
      if (id !== revision.current) return
      if (fixture) {
        setEnvelope(raw)
        setPem(key)
        editContent("")
      }
      const checked = await verifyEnvelope(raw, key)
      if (id === revision.current) setResult(checked)
    } catch (e) {
      if (id === revision.current)
        setError(e instanceof Error ? e.message : "Could not verify signature.")
    } finally {
      if (id === revision.current) setBusy(false)
    }
  }
  async function digest(load = false) {
    const id = ++contentRevision.current
    try {
      const raw = load ? await sample("content.json") : content
      const digest = await crypto.subtle.digest(
        "SHA-256",
        new TextEncoder().encode(raw)
      )
      if (id === contentRevision.current) {
        setContent(raw)
        setHash(bytesToHex(new Uint8Array(digest)))
      }
    } catch {
      if (id === contentRevision.current)
        setError(
          "Content check failed. Check the sample and WebCrypto availability."
        )
    }
  }
  const valid = result?.match != null && result.expected
  return (
    <div className="tool">
      <section className="tool-panel">
        <div className="tool-row">
          <h2>Signed evidence</h2>
          <div className="tool-actions">
            <Button variant="outline" onClick={() => verify("envelope.json")}>
              Load sample
            </Button>
            <Button
              variant="outline"
              onClick={() => verify("tampered_envelope.json")}
            >
              Load tampered sample
            </Button>
          </div>
        </div>
        <div className="tool-grid">
          <CodeField
            label="DSSE envelope"
            value={envelope}
            onChange={(v) => {
              reset()
              setEnvelope(v)
            }}
            placeholder={'{ "payloadType": "application/vnd.in-toto+json", … }'}
          />
          <CodeField
            label="Public key (SPKI PEM)"
            value={pem}
            onChange={(v) => {
              reset()
              setPem(v)
            }}
            placeholder="-----BEGIN PUBLIC KEY-----"
          />
        </div>
        <div className="tool-row">
          <p>Use a public key from a source you trust.</p>
          <div className="tool-actions">
            <Button
              variant="ghost"
              onClick={() => {
                reset()
                setEnvelope("")
                setPem("")
                editContent("")
              }}
            >
              Clear
            </Button>
            <Button
              disabled={busy || !pem.trim() || !envelope.trim()}
              onClick={() => verify()}
            >
              Verify signature
            </Button>
          </div>
        </div>
      </section>
      <div role="status">
        {error ? <strong>{error}</strong> : busy ? "Checking signature…" : null}
      </div>
      {result && (
        <section className="tool-panel">
          <div className="tool-row" role="status">
            <h2>
              {result.match === null
                ? "Invalid signature"
                : result.expected
                  ? "Valid signature"
                  : "Unexpected statement type"}
            </h2>
            <strong>
              {isNaN(result.expires)
                ? "Expiry unknown"
                : result.expires <= result.checkedAt
                  ? "Expired"
                  : "Unexpired"}
            </strong>
          </div>
          <p>
            {valid
              ? "The supplied key signed this statement. Deployment authorization requires separate checks."
              : "Unverified content. Do not rely on the following claims."}
          </p>
          <dl>
            {Object.entries(result.bindings).map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{String(value ?? "—")}</dd>
                {typeof value === "string" && value.length > 30 && (
                  <Copy value={value} />
                )}
              </div>
            ))}
          </dl>
          <details>
            <summary>Decoded statement and signature details</summary>
            <p>
              ECDSA P-256 · SHA-256 · DSSEv1 PAE ({result.bytes} bytes) ·{" "}
              {result.match ?? "No matching signature"}
            </p>
            <pre>{result.statement}</pre>
          </details>
        </section>
      )}
      <section className="tool-panel">
        <div className="tool-row">
          <h2>Configuration check</h2>
          <Button variant="outline" onClick={() => digest(true)}>
            Load sample content
          </Button>
        </div>
        <CodeField
          label="Configuration text (optional)"
          value={content}
          onChange={editContent}
          placeholder="Paste the exact configuration, including whitespace."
        />
        <div className="tool-row">
          <p role="status">
            {hash
              ? valid && result.sha
                ? hash === result.sha.toLowerCase()
                  ? "Matches signed SHA-256"
                  : "Does not match signed SHA-256"
                : "Verify a signature to compare"
              : "Whitespace changes the digest."}
          </p>
          <div className="tool-actions">
            <Button variant="ghost" onClick={() => editContent("")}>
              Clear content
            </Button>
            <Button
              variant="outline"
              disabled={!content}
              onClick={() => digest()}
            >
              Check content
            </Button>
          </div>
        </div>
        {hash && <code>{hash}</code>}
      </section>
    </div>
  )
}
