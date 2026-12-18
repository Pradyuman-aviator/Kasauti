// Only curated exports can be opened by URL. File imports never join this index.
export const featuredReview = {
  id: "run_8213a255633d",
  date: "18 Dec 2026",
  region: "ap-south-1",
  environment: "Staging",
  name: "Ministral 3B",
  verdict: "REVIEW_REQUIRED",
}
export const publishedReviews = [featuredReview]
export const recordPath = (id: string) =>
  "/data/reviews/" + encodeURIComponent(id) + ".json"

export type Finding = { topic: string; text: string; cites?: string[] }
type Usage = { input: number; output: number }
export type Run = {
  id?: string
  engine: string
  final: string
  decision?: "agree" | "escalate"
  status: string
  explanationStatus: string
  model?: string
  summaryModel?: string
  reviewUsage?: Usage
  summaryUsage?: Usage
  steps: Finding[]
  summary: Finding[]
  concerns: Finding[]
  headline?: string
  signed?: boolean
  requests?: number
  forced?: boolean
  limitation?: string
}

function check(condition: unknown): asserts condition {
  if (!condition) throw new Error("Invalid review record")
}

function label(value: unknown, max = 160): string {
  check(typeof value === "string" && value.trim() && value.length <= max)
  return value
}

function findings(
  items: unknown,
  kind: "review" | "summary" | "concern"
): Finding[] {
  check(Array.isArray(items))
  const order =
    kind === "review"
      ? ["change", "coverage", "impact", "evidence"]
      : ["change", "replay", "affected", "next_action"]
  check(kind === "concern" ? items.length <= 8 : items.length === order.length)
  return items.map((item, index) => {
    const topic = label(kind === "concern" ? item.field : item.topic)
    check(kind === "concern" || topic === order[index])
    const text = label(kind === "concern" ? item.why : item.text, 600)
    if (kind === "summary") return { topic, text }
    check(
      Array.isArray(item.cites) &&
        item.cites.length > 0 &&
        item.cites.length <= 8
    )
    const cites = item.cites.map((id: unknown) => label(id))
    check(kind !== "concern" || cites.includes(topic))
    return { topic, text, cites }
  })
}

function usage(value?: {
  input_tokens: number
  output_tokens: number
}): Usage | undefined {
  if (!value || value.input_tokens == null || value.output_tokens == null)
    return
  const { input_tokens: input, output_tokens: output } = value
  check(
    Number.isSafeInteger(input) &&
      input >= 0 &&
      Number.isSafeInteger(output) &&
      output >= 0
  )
  return { input, output }
}

export function parseRun(text: string, expectedId?: string): Run {
  check(text.length <= 1024 * 1024)
  const data = JSON.parse(text)
  const run = data.output ?? data
  const id = run.run_id == null ? undefined : label(run.run_id)
  const engine = run.engine_verdict
  const final = run.final_verdict ?? run.verdict
  check(["PASS", "BLOCKED", "REVIEW_REQUIRED", "INCONCLUSIVE"].includes(engine))
  check(run.verdict == null || run.verdict === final)
  const review = run.review ?? {
    status: run.review_error ? "unavailable" : "missing",
  }
  const explanation = run.explanation?.result ??
    run.explanation ?? { status: run.explain_error ? "unavailable" : "missing" }
  const statuses = ["ok", "unavailable", "disabled", "missing", "rejected"]
  check(
    statuses.includes(review.status) && statuses.includes(explanation.status)
  )
  const ok = review.status === "ok"
  const decision = ok ? review.decision : undefined
  check(!ok || decision === "agree" || decision === "escalate")
  const concerns = ok ? findings(review.concerns, "concern") : []
  check(decision !== "escalate" || concerns.length > 0)
  check(
    final ===
      (engine === "PASS" && decision === "escalate"
        ? "REVIEW_REQUIRED"
        : engine)
  )
  const summary = explanation.status === "ok" ? explanation.summary : undefined
  check(explanation.status !== "ok" || summary)
  const smoke = run.smoke_test
  if (expectedId !== undefined) {
    check(
      id === expectedId &&
        publishedReviews.some(
          (item) => item.id === id && item.verdict === final
        )
    )
    check(
      smoke?.traffic === "SIMULATED" &&
        smoke.forced_review === true &&
        smoke.attestation_issued === false
    )
  }
  if (smoke) {
    check(Number.isSafeInteger(smoke.requests) && smoke.requests >= 0)
    check(
      typeof smoke.attestation_issued === "boolean" &&
        typeof smoke.forced_review === "boolean"
    )
  }
  const signed = run.attestation_id ? true : smoke?.attestation_issued
  check(!signed || final === "PASS")
  return {
    id,
    engine,
    final,
    decision,
    status: review.status,
    explanationStatus: explanation.status,
    model: review.model ? label(review.model) : undefined,
    summaryModel: explanation.model ? label(explanation.model) : undefined,
    reviewUsage: usage(review.usage),
    summaryUsage: usage(explanation.usage),
    steps: ok ? findings(review.steps, "review") : [],
    concerns,
    summary: summary ? findings(summary.steps, "summary") : [],
    headline: summary ? label(summary.headline, 600) : undefined,
    signed,
    requests: smoke?.requests,
    forced: smoke?.forced_review,
    limitation: smoke?.limitation ? label(smoke.limitation, 600) : undefined,
  }
}

export async function loadReview(id: string, signal: AbortSignal) {
  check(publishedReviews.some((item) => item.id === id))
  const response = await fetch(recordPath(id), { cache: "no-cache", signal })
  if (!response.ok) throw new Error("Review unavailable")
  return parseRun(await response.text(), id)
}
