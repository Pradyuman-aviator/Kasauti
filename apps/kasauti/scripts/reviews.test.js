import { expect, test } from "bun:test"
import {
  featuredReview,
  loadReview,
  parseRun,
  recordPath,
} from "../dashboard/features/evidence/review-record"
import { reviewFor } from "../lib/routes"

const id = featuredReview.id
const published = await Bun.file(
  new URL("../public" + recordPath(id), import.meta.url)
).json()
const read = (data) => parseRun(JSON.stringify(data))

test("only the curated staging export is published", async () => {
  const original = await Bun.file(
    new URL(
      "../../../docs/aws-evidence/ministral-stage1-20261218.json",
      import.meta.url
    )
  ).json()
  expect(published).toEqual(original)
  expect(Object.keys(published).sort()).toEqual([
    "engine_verdict",
    "explanation",
    "review",
    "run_id",
    "smoke_test",
    "verdict",
  ])
  const run = parseRun(JSON.stringify(published), id)
  expect(run.decision).toBe("agree")
  expect(run.engine).toBe(run.final)
  expect(run.signed).toBe(false)
  expect(run.forced).toBe(true)
  expect(run.model).toBe("mistral.ministral-3-3b-instruct")
  expect(run.requests).toBe(60)
  expect(run.limitation).toContain("without evidence")
  expect(run.reviewUsage.input).toBe(378)
  expect(run.summaryUsage.output).toBe(66)
  expect(run.summary).toHaveLength(4)
  expect(run.steps).toHaveLength(4)
  expect(reviewFor(id)).toBe("/evidence/?run=" + id)
})

test("unknown and mismatched IDs are rejected before display", async () => {
  await expect(
    loadReview("../../private", new AbortController().signal)
  ).rejects.toThrow("Invalid review record")
  expect(() =>
    parseRun(JSON.stringify({ ...published, run_id: "different" }), id)
  ).toThrow()
})

test("CLI escalation must have a cited concern, only on PASS", () => {
  const cli = {
    engine_verdict: "PASS",
    final_verdict: "REVIEW_REQUIRED",
    review: {
      ...published.review,
      decision: "escalate",
      concerns: [
        { field: "limit", why: "No replay coverage", cites: ["limit"] },
      ],
    },
  }
  expect(read(cli).decision).toBe("escalate")
  expect(read(cli).signed).toBeUndefined()
  expect(() => read({ ...cli, engine_verdict: "BLOCKED" })).toThrow()
  expect(() => read({ ...cli, final_verdict: "PASS" })).toThrow()
  expect(() =>
    read({ ...cli, review: { ...cli.review, concerns: [] } })
  ).toThrow()
  expect(() => read({ ...cli, attestation_id: "impossible" })).toThrow()
})

test("review failures preserve independently available summaries", () => {
  for (const status of ["unavailable", "disabled", "rejected"]) {
    const run = read({
      output: { ...published, review: { ...published.review, status } },
    })
    expect(run.status).toBe(status)
    expect(run.steps).toEqual([])
    expect(run.decision).toBeUndefined()
    expect(run.summary).toHaveLength(4)
  }
  const run = read({ ...published, explanation: undefined, explain_error: {} })
  expect(run.explanationStatus).toBe("unavailable")
  expect(run.steps).toHaveLength(4)
  expect(read({ engine_verdict: "PASS", verdict: "PASS" }).status).toBe(
    "missing"
  )
})

test("invalid or out-of-order findings cannot replace recorded results", () => {
  for (const steps of [
    [],
    [...published.review.steps].reverse(),
    [{ topic: "change", text: {} }],
  ]) {
    expect(() =>
      read({ ...published, review: { ...published.review, steps } })
    ).toThrow()
  }
  expect(() => parseRun("x".repeat(1024 * 1024 + 1))).toThrow()
})
