import type { Metadata } from "next"
import { routes } from "./routes"

export const site = new URL(
  process.env.KASAUTI_SITE_URL ||
    "https://3rckvefrfdnfbuon65dh45c3ea0ubldj.lambda-url.ap-south-1.on.aws/"
)
export const pages = {
  home: [
    "/",
    "Kasauti | Verify configuration changes before deployment",
    "Replay requests against proposed configuration changes, find repairs and enforce signed deployment checks in AWS AppConfig with Kasauti.",
  ],
  docs: [
    routes.docs,
    "Configuration verification guide",
    "Run Kasauti locally, replay a risky payment configuration, inspect contract failures and verify a repair before deploying to AWS AppConfig.",
  ],
  overview: [
    routes.overview,
    "Configuration verification dashboard",
    "Explore recorded Kasauti runs, compare verification outcomes and follow the evidence behind blocked changes and corrective repairs.",
  ],
  evidence: [
    routes.evidence,
    "Replay evidence and repairs",
    "Inspect payment approvals, pricing changes and cleanup scope in three simulated scenarios. Compare the contract violations and proposed repairs.",
  ],
  benchmarks: [
    routes.benchmarks,
    "Configuration safety benchmarks",
    "Compare Kasauti with schema validation, unit tests and rollback alarms on simulated traffic. Review harmful changes caught and harmless changes blocked.",
  ],
  aws: [
    routes.aws,
    "AWS AppConfig deployment evidence",
    "Inspect AWS deployment records for signed configurations, broker checks, IAM restrictions and AppConfig refusals.",
  ],
  playground: [
    routes.playground,
    "Configuration replay playground",
    "Edit a sample configuration, compare it with the baseline and replay simulated traffic. Try a repair or test a deployment refusal.",
  ],
  verifier: [
    routes.verifier,
    "DSSE attestation verifier",
    "Verify a Kasauti DSSE signature with a public key, inspect expiry and compare configuration hashes locally in your browser.",
  ],
} as const

export function pageMetadata(key: keyof typeof pages): Metadata {
  const [path, title, description] = pages[key]
  const url = new URL(path, site).href
  const socialTitle = key === "home" ? title : title + " · Kasauti"
  const image = {
    url: new URL("/kasauti-og.png", site).href,
    width: 1200,
    height: 630,
    alt: "Kasauti configuration verification gate stopping a change before deployment.",
  }
  return {
    title,
    description,
    alternates: { canonical: url },
    openGraph: {
      type: "website",
      siteName: "Kasauti",
      title: socialTitle,
      description,
      url,
      images: [image],
    },
    twitter: {
      card: "summary_large_image",
      title: socialTitle,
      description,
      images: [image],
    },
  }
}
