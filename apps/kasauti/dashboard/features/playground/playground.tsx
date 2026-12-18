"use client"
import { featuredReview } from "../evidence/review-record"
import { reviewFor } from "@/lib/routes"
import Script from "next/script"
import { useSearchParams } from "next/navigation"
import { useCallback, useEffect, useState, useRef } from "react"
import { Button } from "@/dashboard-ui/button"
import { Copy } from "../tool-fields"
import {
  apiBase,
  request,
  RequestError,
  changes,
  type Catalog,
  type Scenario,
  type Outcome,
  type Config,
} from "./api"

const pretty = (obj: unknown) => JSON.stringify(obj, null, 2)
function useFailure() {
  const [error, setError] = useState(""),
    [wait, setWait] = useState(0)
  useEffect(() => {
    if (wait <= 0) return
    const timer = setTimeout(() => setWait(wait - 1), 1000)
    return () => clearTimeout(timer)
  }, [wait])
  const fail = useCallback((e: unknown) => {
    setError(
      e instanceof TypeError
        ? "Cannot reach the playground. Check the API connection."
        : e instanceof Error
          ? e.message
          : "Request failed."
    )
    if (e instanceof RequestError) setWait(e.retry)
  }, [])
  return {
    fail,
    clear: () => setError(""),
    wait,
    alert:
      error || wait ? (
        <p role="alert">
          {error} {wait > 0 && `Retry in ${wait}s.`}
        </p>
      ) : null,
  }
}

export default function Playground() {
  const query = useSearchParams()
  const [ready, setReady] = useState(false)
  return (
    <>
      <Script
        src="/playground/config.js"
        onReady={() => setReady(true)}
        onError={() => setReady(true)}
      />
      {ready ? (
        <Scenarios
          key={query.get("api")}
          override={query.get("api")}
          selected={query.get("preset")}
        />
      ) : (
        <p>Loading playground…</p>
      )}
    </>
  )
}
function Scenarios({
  override,
  selected,
}: {
  override: string | null
  selected: string | null
}) {
  const [catalog, setCatalog] = useState<Catalog>(),
    [attempt, retry] = useState(0)
  const failure = useFailure()
  const [address] = useState(() => {
    try {
      return apiBase(override)
    } catch {
      return ""
    }
  })
  const [allowed, allow] = useState(false)
  const remote = address && !address.startsWith(location.origin + "/")
  const enabled = !!address && (!remote || allowed)
  const { fail } = failure
  useEffect(() => {
    if (!enabled) return
    let current = true
    request(address, "presets").then(
      (data) => {
        if (current) setCatalog(data)
      },
      (e) => {
        if (current) fail(e)
      }
    )
    return () => {
      current = false
    }
  }, [address, attempt, enabled, fail])
  if (!address) return <p role="alert">Invalid API address.</p>
  if (remote && !allowed)
    return (
      <div className="tool">
        <div className="tool-panel">
          <p>
            This link uses an external API. Only continue if you trust {address}{" "}
            with your draft.
          </p>
          <Button onClick={() => allow(true)}>Use this API</Button>
        </div>
      </div>
    )
  if (!catalog)
    return failure.alert ? (
      <div>
        {failure.alert}
        <Button
          disabled={failure.wait > 0}
          onClick={() => {
            failure.clear()
            retry(attempt + 1)
          }}
        >
          Try again
        </Button>
      </div>
    ) : (
      <p role="status">Loading scenarios…</p>
    )
  const scenario =
    catalog.presets.find((p) => p.id === selected) ?? catalog.presets[0]
  return (
    <div className="tool">
      {remote && <p>External API · {address}</p>}
      <div className="tool-panel">
        <label className="tool-field">
          Scenario
          <select
            value={scenario.id}
            onChange={(e) => {
              const url = new URL(location.href)
              url.searchParams.set("preset", e.target.value)
              history.pushState(null, "", url)
            }}
          >
            {catalog.presets.map((p) => (
              <option key={p.id} value={p.id}>
                {p.id} · {p.title}
              </option>
            ))}
          </select>
        </label>
        <p>Expected outcome · {scenario.expect}</p>
        {scenario.hint && (
          <details>
            <summary>Show hint</summary>
            {scenario.hint}
          </details>
        )}
      </div>
      <Workbench
        key={scenario.id}
        scenario={scenario}
        catalog={catalog}
        api={address}
      />
    </div>
  )
}
function Workbench({
  scenario,
  catalog,
  api,
}: {
  scenario: Scenario
  catalog: Catalog
  api: string
}) {
  const payload = scenario.payload,
    scope = scenario.action === "scope"
  const original = pretty(
    scope ? { pending_delete: payload.pending_delete ?? [] } : payload.candidate
  )
  const [draft, setDraft] = useState(original),
    [diff, setDiff] = useState(false)
  const [strategy, setStrategy] = useState(payload.strategy || "lin20-5m"),
    [tamper, setTamper] = useState(!!payload.tamper)
  const [result, show] = useState<Outcome>(),
    [deployment, showDeployment] = useState<Outcome>()
  const [busy, setBusy] = useState(""),
    revision = useRef(0),
    editor = useRef<HTMLTextAreaElement>(null),
    gutter = useRef<HTMLPreElement>(null)
  const failure = useFailure()
  const disabled = !!busy || failure.wait > 0
  function edit(value: string) {
    revision.current++
    setDraft(value)
    setDiff(false)
    setBusy("")
    show(undefined)
    showDeployment(undefined)
    failure.clear()
  }
  async function run(deploy = false, raw = draft) {
    if (disabled) return
    let candidate
    try {
      candidate = JSON.parse(raw)
    } catch {
      setDiff(false)
      failure.fail(Error("Invalid JSON. Fix the candidate and try again."))
      requestAnimationFrame(() => editor.current?.focus())
      return
    }
    const id = ++revision.current
    failure.clear()
    setBusy(
      deploy
        ? "Testing deployment…"
        : scope
          ? "Checking scope…"
          : "Replaying payments…"
    )
    showDeployment(undefined)
    if (!deploy) show(undefined)
    try {
      const response = scope
        ? await request(api, "scope", {
            action: "scope",
            pending_delete: Array.isArray(candidate)
              ? candidate
              : candidate?.pending_delete,
          })
        : await request(api, deploy ? "deploy" : "verify", {
            profile: payload.profile,
            candidate,
            ...(deploy ? { strategy, tamper } : {}),
          })
      if (id === revision.current) (deploy ? showDeployment : show)(response)
    } catch (e) {
      if (id === revision.current) failure.fail(e)
    } finally {
      if (id === revision.current) setBusy("")
    }
  }
  const lines = draft.split("\n").length
  let rows: string[] = []
  if (diff) {
    try {
      rows = changes(
        catalog.baselines[payload.profile].config,
        JSON.parse(draft)
      )
    } catch {
      rows = ["Check the JSON and baseline before comparing."]
    }
  }
  return (
    <>
      <div className="tool-grid">
        <section className="tool-panel">
          <div className="tool-row">
            <h2>{scope ? "Cleanup plan" : "Candidate configuration"}</h2>
            <Button variant="outline" onClick={() => edit(original)}>
              Reset
            </Button>
          </div>
          <div className="tool-row">
            <div className="tool-actions">
              <Button
                variant={diff ? "ghost" : "secondary"}
                aria-pressed={!diff}
                onClick={() => setDiff(false)}
              >
                Edit JSON
              </Button>
              {!scope && (
                <Button
                  variant={diff ? "secondary" : "ghost"}
                  aria-pressed={diff}
                  onClick={() => setDiff(true)}
                >
                  Diff vs baseline
                </Button>
              )}
            </div>
            <Copy value={draft} />
          </div>
          {diff ? (
            <pre className="tool-diff">
              {rows.length ? rows.join("\n\n") : "No changes"}
            </pre>
          ) : (
            <div className="tool-editor">
              <pre aria-hidden ref={gutter}>
                {Array.from(
                  { length: Math.min(lines, 65536) },
                  (_, i) => i + 1
                ).join("\n")}
              </pre>
              <textarea
                aria-label="Candidate JSON"
                ref={editor}
                spellCheck={false}
                wrap="off"
                value={draft}
                onScroll={(e) => {
                  if (gutter.current)
                    gutter.current.scrollTop = e.currentTarget.scrollTop
                }}
                onChange={(e) => edit(e.target.value)}
                onKeyDown={(e) => {
                  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                    e.preventDefault()
                    void run()
                  }
                }}
              />
            </div>
          )}
          <div className="tool-row">
            <p>
              {diff
                ? rows.length + " paths"
                : lines + " lines · Ctrl / ⌘ + Enter"}
            </p>
            <Button disabled={disabled} onClick={() => run()}>
              {scope ? "Check scope" : "Verify"}
            </Button>
          </div>
        </section>
        <section className="tool-panel">
          <h2>Verification</h2>
          <div role="status">{busy || result?.verdict || "Ready to check"}</div>
          {failure.alert}
          {!result && !busy && (
            <p>
              {scope
                ? "Measure the effect of this selector on the simulated inventory. An empty list removes the filter."
                : "Run verification to see affected payments, contract violations and available repairs."}
            </p>
          )}
          {result && (
            <Results
              data={result}
              apply={(value) => {
                edit(pretty(value))
                requestAnimationFrame(() => editor.current?.focus())
              }}
              scoped={() => {
                const value = pretty({ pending_delete: ["md00042", "md00043"] })
                edit(value)
                void run(false, value)
              }}
            />
          )}
          {result && (
            <p>
              <a
                className="underline underline-offset-4"
                href={reviewFor(featuredReview.id)}
              >
                See a recorded AWS review
              </a>{" "}
              · Separate staging run with simulated traffic
            </p>
          )}
          {catalog.limits && (
            <p>
              {catalog.limits.verifications_per_10_min} verifications per 10
              minutes per browser
            </p>
          )}
        </section>
      </div>
      {!scope && (
        <section className="tool-panel">
          <h2>Deployment test</h2>
          <p>
            The playground verifies again before signing. This test uses a
            separate key and simulated AppConfig.
          </p>
          <div className="tool-row">
            <label>
              Strategy{" "}
              <select
                disabled={!!busy}
                value={strategy}
                onChange={(e) => {
                  setStrategy(e.target.value)
                  showDeployment(undefined)
                }}
              >
                <option value="lin20-5m">Linear 20% over 5 min</option>
                <option>AllAtOnce</option>
              </select>
            </label>
            <label>
              <input
                type="checkbox"
                disabled={!!busy}
                checked={tamper}
                onChange={(e) => {
                  setTamper(e.target.checked)
                  showDeployment(undefined)
                }}
              />{" "}
              Tamper after signing
            </label>
            <Button disabled={disabled} onClick={() => run(true)}>
              Sign &amp; deploy
            </Button>
          </div>
          {deployment && (
            <>
              <strong role="status">
                {deployment.deployed ? "Deployed" : "Deployment refused"}
              </strong>
              <p>Verification · {deployment.verdict}</p>
              {deployment.steps?.map((s, i) => (
                <div className="tool-item" key={i}>
                  <strong>
                    {s.step} · {s.outcome}
                  </strong>
                  <p>{s.reason}</p>
                  {s.sha256 && (
                    <code>
                      {s.attestation} · {s.keyid} · {s.strategy}
                      <br />
                      {s.sha256}
                    </code>
                  )}
                </div>
              ))}
              <details>
                <summary>Deployment response</summary>
                <pre>{pretty(deployment)}</pre>
              </details>
            </>
          )}
        </section>
      )}
    </>
  )
}

function Results({
  data,
  apply,
  scoped,
}: {
  data: Outcome
  apply: (v: Config) => void
  scoped: () => void
}) {
  return (
    <>
      {data.message && <p>{data.message}</p>}
      {data.inventory_size != null && (
        <>
          <label>
            Authorized · {data.authorized_abs} of {data.inventory_size}
            <progress value={data.authorized_abs} max={data.inventory_size} />
          </label>
          <label>
            Actual effect · {data.effect} of {data.inventory_size}
            <progress value={data.effect} max={data.inventory_size} />
          </label>
          <p>{data.target_examples?.join(", ")}</p>
          <code>{data.target_set_sha256}</code>
          {data.verdict !== "PASS" && (
            <Button variant="outline" onClick={scoped}>
              Check a 2-mandate plan
            </Button>
          )}
        </>
      )}
      {data.corpus && <p>{data.corpus.requests} simulated payments replayed</p>}
      {data.reasons?.map((r, i) => (
        <div key={i} className="tool-item">
          <strong>
            {r.id || r.field} · {r.effect}
          </strong>
          <p>
            {r.requests ?? r.count} of {r.of}{" "}
            {r.from !== undefined && `· ${String(r.from)} → ${String(r.to)}`}
          </p>
          {r.why}
          {r.examples?.length ? (
            <details>
              <summary>Examples</summary>
              {r.examples.join(", ")}
            </details>
          ) : null}
        </div>
      ))}
      {data.repair && (
        <>
          <h3>Repair options</h3>
          {data.repair.note}
          {data.repair.options.map((o) => (
            <div key={o.option} className="tool-item">
              <strong>
                {o.verdict} · Keep {o.kept} of {o.of}
              </strong>
              <p>Revert {o.revert.join(", ")}</p>
              {o.candidate && (
                <Button variant="outline" onClick={() => apply(o.candidate!)}>
                  Apply this repair
                </Button>
              )}
            </div>
          ))}
          <p>{data.repair.guarantee}</p>
        </>
      )}
      <details>
        <summary>Verification response</summary>
        <pre>{pretty(data)}</pre>
      </details>
    </>
  )
}
