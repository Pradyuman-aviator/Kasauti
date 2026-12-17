import type { CSSProperties } from "react";
import { IconArrowRight, IconBook, IconBrandGithub, IconCheck, IconChevronDown, IconChevronRight, IconFingerprint, IconGitPullRequest, IconShieldCheck, IconTerminal2, IconWaveSine, IconX } from "@tabler/icons-react";
import { TaglineReveal } from "./interactions";
import { PublicNav, repository } from "./PublicNav";

const demo = "/playground/?preset=N1";
const stages = [
  { icon: IconWaveSine, title: "Replay the change", text: "Run the same requests through your baseline and candidate configurations." },
  { icon: IconGitPullRequest, title: "Find a repair", text: "Inspect what changed and recheck a candidate repair before applying it." },
  { icon: IconFingerprint, title: "Verify the proof", text: "Bind signed evidence to the change and check it at deployment time." },
];
const questions = [
  ["Do I need an AWS account?", "No. The playground runs a simulated demo without requesting AWS credentials."],
  ["What changes can I try?", "Try risky payment approvals, a pricing unit slip, or a cleanup selector that touches too many records."],
  ["How do I know a repair passes?", "The dashboard shows the re-verification verdict. In the playground you can apply a candidate repair and verify again."],
  ["Can I check the signed evidence myself?", "Yes. The browser verifier includes a valid sample and a tampered sample you can compare."],
  ["Where do the numbers come from?", "They come from recorded replay fixtures and benchmark runs. The demo traffic is simulated."],
  ["What can Kasauti miss?", "Coverage depends on the requests and contracts used in verification. The benchmark and stress reports publish misses and false blocks."],
];
// N1, recorded: the steps the verification record plays through on load.
const timeline = [
  { label: "Replayed requests", value: "2,000", tone: "neutral" },
  { label: "Declines turned into approvals", value: "37", tone: "blocked" },
  { label: "Candidate v43", value: "Blocked", tone: "blocked", badge: true },
  { label: "Repair: revert 2 interacting edits", value: "152 of 154 kept", tone: "neutral" },
  { label: "Re-verified repair", value: "Pass", tone: "pass", badge: true },
] as const;

const step = (i: number) => ({ "--i": i }) as CSSProperties;

function RunDemo() {
  return <a href={demo} className="launch-button">Run the demo <IconArrowRight size={17} aria-hidden /></a>;
}

function ReplayPreview() {
  return (
    <figure className="replay-preview" style={step(3)}>
      <div className="preview-bar"><IconTerminal2 size={17} aria-hidden /><span>Verification record</span><code>N1 / v42 → v43</code></div>
      <ol className="preview-timeline">
        {timeline.map(({ label, value, tone, ...rest }, i) => (
          <li key={label} data-tone={tone} style={step(i)}>
            <span className="preview-dot" aria-hidden>{tone === "pass" ? <IconCheck size={12} /> : tone === "blocked" ? <IconX size={12} /> : null}</span>
            <span className="preview-label">{label}</span>
            {"badge" in rest ? <strong className="preview-badge">{value}</strong> : <code>{value}</code>}
          </li>
        ))}
      </ol>
      <figcaption>Recorded outcome on simulated payment traffic</figcaption>
    </figure>
  );
}

export default function Landing() {
  return (
    <div className="landing">
      <a className="skip-public" href="#main">Skip to content</a>
      <PublicNav />
      <main id="main" className="public-width">
        <section className="public-hero">
          <div className="hero-copy">
            <p className="hero-eyebrow" style={step(0)}><IconShieldCheck size={16} aria-hidden /> Verification gate for AWS AppConfig</p>
            <h1 style={step(1)}>Catch risky config changes before they ship.</h1>
            <p className="hero-lede" style={step(2)}>Kasauti replays requests against a proposed configuration, shows what would change, and verifies a repair before AWS AppConfig can deploy it.</p>
            <div className="hero-actions" style={step(3)}>
              <RunDemo />
              <a className="ghost-button" href="/docs/"><IconBook size={17} aria-hidden /> Read the guide</a>
            </div>
          </div>
          <ReplayPreview />
        </section>

        <section className="public-section reveal" aria-labelledby="change-heading">
          <div className="section-intro">
            <h2 id="change-heading">See what changes in practice.</h2>
            <p>In the payment demo, two edits interacted to approve risky payments. Kasauti identified the change and verified a repair that kept 152 of the 154 edits.</p>
          </div>
          <div className="compare">
            <article className="compare-card" data-tone="blocked">
              <header><span>Candidate v43</span><strong>Blocked</strong></header>
              <p><b>37</b> of 2,000 replayed payments move from decline to approve.</p>
              <code>no-new-risky-approvals</code>
            </article>
            <IconArrowRight className="compare-arrow" size={22} aria-hidden />
            <article className="compare-card" data-tone="pass">
              <header><span>Repaired candidate</span><strong>Pass</strong></header>
              <p><b>152</b> of 154 edits kept after reverting the two that interacted.</p>
              <code>re-verified on the same traffic</code>
            </article>
          </div>
          <a className="public-text-link" href="/evidence/?scenario=N1">Inspect the recorded evidence <IconChevronRight size={16} aria-hidden /></a>
        </section>

        <TaglineReveal />

        <section className="public-section reveal" aria-labelledby="workflow-heading">
          <h2 id="workflow-heading">From change to evidence.</h2>
          <ol className="public-grid">{stages.map(({ icon: Icon, title, text }, i) => (
            <li key={title} style={step(i)}>
              <span className="stage-num">{i + 1}</span>
              <Icon size={24} aria-hidden />
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}</ol>
          <div className="proof-links"><a href="/benchmarks/">Benchmark results <IconChevronRight size={16} aria-hidden /></a><a href="/aws-evidence/">AWS deployment evidence <IconChevronRight size={16} aria-hidden /></a></div>
        </section>

        <section className="public-section faq reveal" aria-labelledby="faq-heading"><h2 id="faq-heading">Questions about the demo.</h2>
          <div>{questions.map(([question, answer]) => (
            <details key={question}>
              <summary>{question}<IconChevronDown className="faq-chevron" size={18} aria-hidden /></summary>
              <p>{answer}</p>
            </details>
          ))}</div>
        </section>

        <section className="final-action reveal">
          <div><h2>Try a change yourself.</h2><p>Run the recorded payment scenario and see the difference a single repair makes.</p></div>
          <RunDemo />
        </section>
      </main>
      <footer className="public-width public-footer"><a className="public-brand" href="/"><IconShieldCheck size={21} aria-hidden />Kasauti</a><nav aria-label="Footer"><a href="/verify/">Attestation verifier</a><a href={repository}><IconBrandGithub size={17} aria-hidden /> Source</a></nav></footer>
    </div>
  );
}
