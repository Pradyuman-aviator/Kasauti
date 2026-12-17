import { CodeBlock } from "@/components/ui/code-block";
import { TableOfContents } from "@/components/ui/table-of-contents";
import { IconArrowLeft, IconArrowRight, IconShieldCheck } from "@tabler/icons-react";

const topics = [
  { id: "first-run", title: "Start with the payment demo", text: "Open the N1 preset and choose Verify. The recorded change makes the velocity limit and fallback rules interact, turning declines into approvals.", href: "/playground/?preset=N1", action: "Open N1 in the playground" },
  { id: "verdicts", title: "Read the verdict", text: "The evidence page shows the baseline and candidate versions, the affected rule, the observed transition, and the number of requests affected.", href: "/evidence/?scenario=N1", action: "Read recorded evidence" },
  { id: "repairs", title: "Apply and verify a repair", text: "In the playground, apply a passing repair and run Verify again. Compare the result with the original blocked candidate.", href: "/playground/?preset=N1", action: "Try the repair flow" },
  { id: "attestation", title: "Check a signed attestation", text: "The verifier checks the signed envelope in your browser. Load the valid sample, then load the tampered sample to see how verification fails.", href: "/verify/", action: "Open the verifier" },
  { id: "enforcement", title: "Follow enforcement on AWS", text: "A deployment broker checks the attested change. The AppConfig extension independently checks it again before allowing deployment.", href: "/aws-evidence/", action: "View recorded AWS results" },
];
export default function Docs() {
  return <main className="landing"><div className="public-width docs-layout">
    <aside><a className="public-brand" href="/"><IconShieldCheck size={22} aria-hidden />Kasauti</a><nav className="docs-section-links" aria-label="On this page">{topics.map(({id,title}) => <a key={id} href={`#${id}`}>{title}</a>)}</nav><TableOfContents className="docs-section-rail" aria-label="On this page" items={topics.map(({id,title}) => ({id,label:title}))} /></aside>
    <article><a className="source-link" href="/dashboard/"><IconArrowLeft size={16} aria-hidden /> Dashboard</a>
      <h1 className="docs-title">Developer guide</h1>
      <p>Follow a config change from its first replay through repair, attestation, and deployment.</p>
      {topics.map(({id,title,text,href,action}) => <section className="public-section" key={id} id={id}><h2>{title}</h2><p>{text}</p>{id === "first-run" && (
        <CodeBlock title="Run N1 from the repository root" language="sh" code="bun run kasauti demo N1" wrap />
      )}<a className="public-text-link" href={href}>{action} <IconArrowRight size={16} aria-hidden /></a></section>)}
    </article>
  </div></main>;
}
