import { Button } from "@/components/ui/button";
import { IconArrowRight, IconBrandGithub, IconCheck, IconChevronRight, IconFingerprint, IconGitPullRequest, IconShieldCheck, IconTerminal2, IconWaveSine } from "@tabler/icons-react";
import { ThemeSwitch, TaglineReveal } from "./interactions";

const demo = "/playground/?preset=N1";
const repository = "https://github.com/Pradyuman-aviator/Kasauti";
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

function RunDemo() {
  return <Button render={<a href={demo} />} className="launch-button">Run the demo <IconArrowRight size={17} aria-hidden /></Button>;
}

function ReplayPreview() {
  return (
    <figure className="replay-preview">
      <div className="preview-bar"><IconTerminal2 size={17} aria-hidden /><span>Verification record</span><code>N1 / v42 → v43</code></div>
      <div className="preview-body">
        <div className="preview-verdict"><span>Risky payment approvals</span><strong>Blocked</strong></div>
        <div className="preview-stat"><b>37</b><span>of 2,000 requests changed<br />from decline to approve</span></div>
        <div className="preview-row"><span>Candidate changes</span><code>154 edits</code></div>
        <div className="preview-row"><span><IconCheck size={16} aria-hidden /> Passing repair</span><code>153 edits kept</code></div>
      </div>
      <figcaption>Recorded outcome on simulated payment traffic</figcaption>
    </figure>
  );
}

export default function Landing() {
  return (
    <div className="landing">
      <a className="skip-public" href="#main">Skip to content</a>
      <header className="public-nav">
        <a className="public-brand" href="/"><IconShieldCheck size={23} aria-hidden />Kasauti</a>
        <nav aria-label="Primary"><a href="/dashboard/">Dashboard</a><a href="/docs/">Docs</a></nav>
        <ThemeSwitch />
      </header>
      <main id="main" className="public-width">
        <section className="public-hero">
          <div><h1>Catch risky config changes before they ship.</h1>
          <p>Kasauti replays requests against a proposed configuration, shows what would change, and verifies a repair before AWS AppConfig can deploy it.</p>
          <RunDemo /></div>
          <ReplayPreview />
        </section>
        <section className="public-section" aria-labelledby="change-heading">
          <div className="section-intro"><h2 id="change-heading">See what changes in practice.</h2><p>In the payment demo, two edits interacted to approve risky payments. Kasauti identified the change and verified a repair that kept 153 of the 154 edits.</p></div>
          <a className="public-text-link" href="/evidence/?scenario=N1">Inspect the recorded evidence <IconChevronRight size={16} aria-hidden /></a>
        </section>
        <TaglineReveal />
        <section className="public-section" aria-labelledby="workflow-heading">
          <h2 id="workflow-heading">From change to evidence.</h2>
          <ol className="public-grid">{stages.map(({icon: Icon, title, text}) => <li key={title}><Icon size={25} aria-hidden /><h3>{title}</h3><p>{text}</p></li>)}</ol>
          <div className="proof-links"><a href="/benchmarks/">Benchmark results <IconChevronRight size={16} aria-hidden /></a><a href="/aws-evidence/">AWS deployment evidence <IconChevronRight size={16} aria-hidden /></a></div>
        </section>
        <section className="public-section faq" aria-labelledby="faq-heading"><h2 id="faq-heading">Questions about the demo.</h2>
          <div>{questions.map(([question, answer]) => <details key={question}><summary>{question}</summary><p>{answer}</p></details>)}</div>
        </section>
        <section className="public-section final-action"><h2>Try a change yourself.</h2><p>Run the recorded payment scenario and see the difference a single repair makes.</p><RunDemo /></section>
      </main>
      <footer className="public-width public-footer"><a className="public-brand" href="/"><IconShieldCheck size={21} aria-hidden />Kasauti</a><nav aria-label="Footer"><a href="/verify/">Attestation verifier</a><a href={repository}><IconBrandGithub size={17} aria-hidden /> Source</a></nav></footer>
    </div>
  );
}
