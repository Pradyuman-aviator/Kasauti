import { pageMetadata } from "@/lib/seo"
import { SiteHeader } from "@/components/landing/interactions"
import { Action } from "@/components/shared/navigation"
import { CopyButton } from "@/components/shared/copy-button"
import { RepairList } from "@/components/shared/repair-list"
import { ReplayDiffPanel } from "@/components/landing/replay-diff-panel"
import { VerdictBadge } from "@/dashboard/components/dashboard/evidence-ui"
import { routes, demo, evidenceFor } from "@/lib/routes"
import { ArrowRight, Down } from "@/lib/icons"
import n1 from "@/public/data/n1.json"
import { Contents } from "./contents"
import "./guide.css"

export const metadata = pageMetadata("docs")
const command = "bun run kasauti demo N1"
const { verify, repair } = n1
const topics = [
  { id: "first-run", label: "Payment demo", title: "Run the payment demo" },
  { id: "verdicts", label: "Verdicts", title: "Read the verdict" },
  { id: "repairs", label: "Repairs", title: "Compare the repairs" },
  {
    id: "attestation",
    label: "Attestation",
    title: "Check a signed attestation",
  },
  {
    id: "enforcement",
    label: "AWS enforcement",
    title: "Follow the deployment decision",
  },
]

function Topic({
  index,
  children,
}: {
  index: number
  children: React.ReactNode
}) {
  const topic = topics[index]
  return (
    <section id={topic.id} tabIndex={-1} aria-labelledby={topic.id + "-title"}>
      <h2 id={topic.id + "-title"}>
        <a href={"#" + topic.id}>{topic.title}</a>
      </h2>
      {children}
    </section>
  )
}

export default function Docs() {
  return (
    <div className="landing home-page docs-page">
      <a className="skip-public" href="#guide">
        Skip to guide
      </a>
      <SiteHeader />
      <main id="guide" className="home-width guide">
        <Contents items={topics} />
        <article>
          <header>
            <p className="home-label">Documentation / N1</p>
            <h1>Developer guide</h1>
            <p>
              Follow a payment policy change from a blocked replay to a verified
              repair and an AWS deployment decision.
            </p>
          </header>
          <Topic index={0}>
            <p>
              Open the N1 preset and choose <strong>Verify</strong>. The demo
              uses simulated payments and requires no AWS credentials.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Action href={demo}>
                Open N1 demo <ArrowRight aria-hidden />
              </Action>
              <Action variant="ghost" href={evidenceFor("N1")}>
                Inspect evidence
              </Action>
            </div>
            <div className="guide-command">
              <div className="flex items-center justify-between gap-2 border-b border-[var(--line)] px-4 py-2 text-sm text-muted-foreground">
                With Bun installed, run from the repository root
                <CopyButton label="command" value={command} />
              </div>
              <pre className="p-4 font-mono text-sm whitespace-pre-wrap">
                {command}
              </pre>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-sm">
              Expected candidate verdict{" "}
              <VerdictBadge verdict={verify.verdict} />
            </div>
          </Topic>
          <Topic index={1}>
            <p>
              Compare baseline v{verify.versions.baseline} with candidate v
              {verify.versions.candidate}. The fallback and velocity rules
              interact. Some payments that were declined would now be approved.
            </p>
            <ul className="divide-y divide-[var(--line)]">
              {verify.reasons
                .filter((r) => r.field === "$.decision")
                .map((r) => (
                  <li
                    key={r.from}
                    className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"
                  >
                    <div>
                      <code>
                        {r.from} → {r.to}
                      </code>
                      <p className="text-muted-foreground">
                        {r.count} of {r.of.toLocaleString("en-US")} requests
                      </p>
                    </div>
                    <VerdictBadge verdict={r.effect} />
                  </li>
                ))}
            </ul>
            <p>
              A new risky approval blocks this candidate. A change from an extra
              security check to approval requires independent review.
            </p>
            <Action href={evidenceFor("N1")} variant="outline">
              Read verification details
            </Action>
          </Topic>
          <Topic index={2}>
            <p>
              Only reverting both interacting edits passes. Each single-edit
              repair requires independent review. In the playground, apply that
              repair and choose <strong>Verify</strong> again.
            </p>
            <RepairList options={repair.options} />
            <details>
              <summary>
                <Down size={16} aria-hidden /> Explore the recorded repairs
              </summary>
              <ReplayDiffPanel />
            </details>
            <Action href={demo} variant="outline">
              Try the repair
            </Action>
          </Topic>
          <Topic index={3}>
            <p>
              In the browser verifier, choose <strong>Load sample</strong>, then{" "}
              <strong>Verify</strong>. The signature should validate. Repeat
              with <strong>Load tampered sample</strong>. Verification should
              fail because the signed content changed.
            </p>
            <details>
              <summary>
                <Down size={16} aria-hidden /> What does the verifier check?
              </summary>
              <p>
                It checks the envelope’s signature against the supplied public
                key locally. A valid signature alone does not authorize a
                rollout.
              </p>
            </details>
            <Action href={routes.verifier} variant="outline">
              Open verifier
            </Action>
          </Topic>
          <Topic index={4}>
            <p>
              The deployment broker checks the attested change. An AWS AppConfig
              extension independently checks the content before deployment.
              Compare the accepted repair with the refused direct deployment in
              the recorded run.
            </p>
            <Action href={routes.aws}>
              View AWS evidence <ArrowRight aria-hidden />
            </Action>
          </Topic>
        </article>
      </main>
    </div>
  )
}
