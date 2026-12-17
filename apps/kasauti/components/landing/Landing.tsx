import { IconBrandGithub, IconChevronDown, IconFingerprint, IconGitPullRequest, IconShieldCheck, IconWaveSine } from "@tabler/icons-react";
import { TaglineReveal } from "./interactions";
import { PublicNav, repository } from "./PublicNav";
import { Touchstone } from "./Touchstone";

const demo = "/playground/?preset=N1";
const stages = [
  { icon: IconWaveSine, title: "Replay the change", text: "The same recorded requests run through the current configuration and the proposed one, side by side." },
  { icon: IconGitPullRequest, title: "Find the smallest repair", text: "When the change does harm, Kasauti looks for the fewest edits to revert and verifies the result again." },
  { icon: IconFingerprint, title: "Sign what passed", text: "The verdict is signed with AWS KMS, and AppConfig refuses any deployment that does not carry it." },
];
const questions = [
  ["Do I need an AWS account?", "No. The playground runs a simulated demo without requesting AWS credentials."],
  ["What changes can I try?", "Try risky payment approvals, a pricing unit slip, or a cleanup selector that touches too many records."],
  ["How do I know a repair passes?", "The dashboard shows the re-verification verdict. In the playground you can apply a candidate repair and verify again."],
  ["Can I check the signed evidence myself?", "Yes. The browser verifier includes a valid sample and a tampered sample you can compare."],
  ["Where do the numbers come from?", "They come from recorded replay fixtures and benchmark runs. The demo traffic is simulated."],
  ["What can Kasauti miss?", "Coverage depends on the requests and contracts used in verification. The benchmark and stress reports publish misses and false blocks."],
];

export default function Landing() {
  return (
    <div className="landing">
      <a className="skip-public" href="#main">Skip to content</a>
      <PublicNav />
      <main id="main" className="public-width">
        <section className="public-hero">
          <div className="hero-copy">
            <h1>Test every config change before it ships.</h1>
            <p className="hero-lede">Kasauti replays real requests against a proposed AWS AppConfig change, blocks the ones that cause harm, and verifies the smallest repair before anything deploys.</p>
            <div className="hero-actions">
              <a href={demo} className="launch-button">Run the payment demo</a>
              <a className="ghost-button" href="/evidence/?scenario=N1">See the recorded evidence</a>
            </div>
          </div>
          <Touchstone />
        </section>

        <TaglineReveal />

        <section className="public-section" aria-labelledby="workflow-heading">
          <h2 id="workflow-heading">From change to signed verdict.</h2>
          <ol className="public-grid">{stages.map(({ icon: Icon, title, text }, i) => (
            <li key={title}>
              <span className="stage-num" aria-hidden>{i + 1}</span>
              <Icon size={22} aria-hidden />
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}</ol>
          <p className="proof-links"><a href="/benchmarks/">Benchmark results</a><a href="/aws-evidence/">AWS deployment evidence</a><a href="/docs/">Developer guide</a></p>
        </section>

        <section className="public-section faq" aria-labelledby="faq-heading"><h2 id="faq-heading">Questions about the demo.</h2>
          <div>{questions.map(([question, answer]) => (
            <details key={question}>
              <summary>{question}<IconChevronDown className="faq-chevron" size={18} aria-hidden /></summary>
              <p>{answer}</p>
            </details>
          ))}</div>
        </section>

        <section className="final-action">
          <div><h2>Try a change yourself.</h2><p>Edit the recorded payment config, verify it, and apply the repair Kasauti finds.</p></div>
          <a href={demo} className="launch-button">Open the playground</a>
        </section>
      </main>
      <footer className="public-width public-footer"><a className="public-brand" href="/"><IconShieldCheck size={21} aria-hidden />Kasauti</a><nav aria-label="Footer"><a href="/verify/">Attestation verifier</a><a href={repository}><IconBrandGithub size={17} aria-hidden /> Source</a></nav></footer>
    </div>
  );
}
