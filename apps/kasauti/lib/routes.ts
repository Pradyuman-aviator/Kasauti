export const routes = {
  overview: "/dashboard/",
  evidence: "/evidence/",
  benchmarks: "/benchmarks/",
  aws: "/aws-evidence/",
  docs: "/docs/",
  playground: "/playground/index.html",
  verifier: "/verify/index.html",
} as const
export const demo = routes.playground + "?preset=N1"
export const evidenceFor = (scenario: string) =>
  routes.evidence + "?scenario=" + encodeURIComponent(scenario)
