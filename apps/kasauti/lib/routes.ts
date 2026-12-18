export const routes = {
  overview: "/dashboard/",
  evidence: "/evidence/",
  benchmarks: "/benchmarks/",
  aws: "/aws-evidence/",
  docs: "/docs/",
  playground: "/playground/",
  verifier: "/verify/",
} as const
export const demo = routes.playground + "?preset=N1"
export const evidenceFor = (scenario: string) =>
  routes.evidence + "?scenario=" + encodeURIComponent(scenario)

export const reviewFor = (runId: string) =>
  routes.evidence + "?run=" + encodeURIComponent(runId)
