import Link from "next/link"
import { ArrowUpRight } from "@/lib/icons"
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion"
import { gates, totals } from "@/lib/benchmark-data"
import n1 from "@/public/data/n1.json"
import { SiteHeader } from "./interactions"
import { Stage2GatePanel } from "./stage2-gate-panel"
import { FlowDiagram } from "./flow-diagram"
import { Action, Brand } from "@/components/shared/navigation"
import { demo, routes, evidenceFor } from "@/lib/routes"
import { DemoActions, Feature } from "./shared"
import { questions, repository } from "./content"
import { RequestTraceTable } from "./request-trace-table"
import { ReplayDiffPanel } from "./replay-diff-panel"
import { Results } from "./results"

const [kasauti] = gates
const repair = n1.repair.options[0]
const metrics = [
  [
    `${kasauti.harmful} / ${totals.harmful}`,
    "Harmful changes blocked",
    routes.benchmarks,
  ],
  ["106 / 106", "Gate attacks stopped", repository + "#readme"],
  [
    "18 / 18",
    "VPC replays matched local runs",
    repository + "/blob/main/docs/validation/sandbox-families.md",
  ],
]

function Hero() {
  return (
    <section className="grid items-center gap-9 py-14 sm:py-20 lg:grid-cols-[1.05fr_1fr] lg:gap-10 lg:py-24">
      <div className="flex flex-col items-start gap-6">
        <h1 className="max-w-[16ch] text-[clamp(2.4rem,5.2vw,4.25rem)] leading-[1.04] font-semibold tracking-[-0.055em] text-balance">
          Catch risky config changes before they ship.
        </h1>
        <p className="max-w-lg text-base leading-relaxed text-pretty text-muted-foreground sm:text-lg">
          Replay requests against a proposed configuration, see which decisions
          change, and verify a repair before AWS AppConfig deploys it.
        </p>
        <div className="flex flex-col gap-3">
          <DemoActions />
          <span className="text-xs text-muted-foreground">
            Simulated traffic. No AWS account required.
          </span>
        </div>
      </div>
      <FlowDiagram />
    </section>
  )
}

function BenchmarkStrip() {
  return (
    <section
      aria-label="Recorded benchmark results"
      className="grid gap-6 border-y border-[var(--line)] py-7 sm:grid-cols-3"
    >
      {metrics.map(([value, label, href]) => (
        <a
          key={label}
          href={href}
          className="group flex flex-col items-start gap-1 sm:not-first:border-l sm:not-first:border-[var(--line)] sm:not-first:pl-6 lg:not-first:pl-12"
        >
          <span className="font-mono text-xl font-medium tracking-tight tabular-nums sm:text-2xl">
            {value}
          </span>
          <span className="inline-flex items-center gap-1 text-sm text-muted-foreground group-hover:text-foreground">
            {label}
            <ArrowUpRight className="shrink-0" size={14} aria-hidden />
          </span>
        </a>
      ))}
    </section>
  )
}

function Walkthrough() {
  return (
    <>
      <Feature
        id="workflow"
        label="01 / Replay"
        title="Same request. Different decision."
        visual={<RequestTraceTable />}
      >
        <p>
          Two policy edits turned payment declines into approvals. Compare the
          decisions from baseline v{n1.verify.versions.baseline} and candidate v
          {n1.verify.versions.candidate} in the recorded payment replay.
        </p>
        <Action variant="outline" href={evidenceFor("N1")}>
          Inspect evidence <ArrowUpRight aria-hidden />
        </Action>
      </Feature>
      <Feature
        id="repair"
        reverse
        label="02 / Repair"
        title="Keep the changes that work."
        visual={<ReplayDiffPanel />}
      >
        <p>
          Both repairs keep {repair.kept} of {repair.of} edits. Restoring the
          fallback rule passes verification. Restoring the velocity limit leaves
          decisions that need independent review.
        </p>
        <Action variant="outline" href={demo}>
          Try the repair
        </Action>
      </Feature>
      <Feature
        id="gate"
        label="03 / Verify and enforce"
        title="Check the proof before deployment."
        visual={<Stage2GatePanel />}
      >
        <p>
          Step Functions coordinates replay and repair. AWS KMS signs the
          evidence, and the AppConfig gate checks the configuration and rollout
          strategy.
        </p>
        <p>
          Try changing the signed configuration or forcing an all-at-once
          rollout in the gate simulator.
        </p>
        <div className="flex flex-wrap gap-2">
          <Action variant="outline" href={routes.aws}>
            AWS evidence
          </Action>
          <Action variant="ghost" href={routes.verifier}>
            Verify a signature
          </Action>
        </div>
      </Feature>
    </>
  )
}

function Footer() {
  return (
    <footer className="home-width grid grid-cols-2 gap-8 py-12 text-sm sm:grid-cols-4">
      <div>
        <Brand />
      </div>
      {Object.entries({
        Product: [
          ["Dashboard", routes.overview],
          ["Playground", demo],
          ["Verifier", routes.verifier],
        ],
        Resources: [
          ["Documentation", routes.docs],
          ["Benchmarks", routes.benchmarks],
          ["AWS evidence", routes.aws],
        ],
        Project: [["GitHub", repository]],
      }).map(([group, items]) => (
        <nav
          key={group}
          aria-label={group}
          className="flex flex-col items-start gap-3"
        >
          <strong className="font-medium">{group}</strong>
          {items.map(([name, url]) => (
            <a
              key={url}
              href={url}
              className="text-muted-foreground hover:text-foreground"
            >
              {name}
            </a>
          ))}
        </nav>
      ))}
    </footer>
  )
}

export default function Landing() {
  return (
    <div className="landing home-page">
      <a className="skip-public" href="#main">
        Skip to content
      </a>
      <SiteHeader />
      <main id="main" className="home-width">
        <Hero />
        <BenchmarkStrip />
        <Walkthrough />
        <Feature
          id="benchmarks"
          label="Benchmarks / Development set"
          title="How does Kasauti compare?"
          visual={<Results />}
        >
          <p>
            In a simulated test of 140 configuration changes, Kasauti blocked{" "}
            {kasauti.harmful} of {totals.harmful} harmful changes. It also
            blocked {kasauti.harmless} of {totals.harmless} harmless changes.
            Compare both rates across five verification methods.
          </p>
          <Action variant="outline" href={routes.benchmarks}>
            View benchmark results <ArrowUpRight aria-hidden />
          </Action>
        </Feature>
        <Feature
          id="faq"
          label="FAQ"
          title="Frequently asked questions"
          visual={
            <Accordion className="w-full">
              {questions.map(([question, answer]) => (
                <AccordionItem key={question} value={question}>
                  <AccordionTrigger>{question}</AccordionTrigger>
                  <AccordionContent>{answer}</AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          }
        >
          <Link
            className="inline-flex items-center gap-1 text-sm text-[var(--link-ink)]"
            href={routes.docs}
          >
            Read the docs <ArrowUpRight size={15} aria-hidden />
          </Link>
        </Feature>
        <section className="home-section flex flex-col items-center gap-6 text-center">
          <h2>See what your next change would do.</h2>
          <p className="text-muted-foreground">
            Run the payment replay and inspect the evidence.
          </p>
          <DemoActions docs />
        </section>
      </main>
      <Footer />
    </div>
  )
}
