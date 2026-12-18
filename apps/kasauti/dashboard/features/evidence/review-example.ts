import type { Run } from "./review-record"

const field = "categories.5411.mdr_rate"
export const sample: Run = {
  engine: "PASS",
  final: "REVIEW_REQUIRED",
  status: "ok",
  decision: "escalate",
  explanationStatus: "ok",
  signed: false,
  steps: [
    {
      topic: "Change",
      text: "The merchant fee rate increased.",
      cites: [field],
    },
    { topic: "Coverage", text: "Field coverage is unknown.", cites: [field] },
    {
      topic: "Impact",
      text: "Fees could rise for merchants outside the replay.",
      cites: [field],
    },
    {
      topic: "Evidence",
      text: "The replay reports no violation.",
      cites: ["requests"],
    },
  ],
  concerns: [
    {
      topic: field,
      text: "Confirm the rate for merchants missing from the replay.",
      cites: [field],
    },
  ],
  headline: "The second reviewer requested a human check.",
  summary: [
    { topic: "Change", text: "The proposed change raises a category fee." },
    { topic: "Replay", text: "The engine passed the recorded traffic." },
    {
      topic: "Affected",
      text: "Coverage for this merchant category is unknown.",
    },
    {
      topic: "Next action",
      text: "Check the fee against the merchant agreement.",
    },
  ],
}
