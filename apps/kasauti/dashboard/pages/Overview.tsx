import { ArrowRight, FlaskConical, GitPullRequest, LockKeyhole, ShieldCheck } from "lucide-react";
import { EvidenceBadges, VerdictBadge } from "@/dashboard/components/dashboard/EvidenceUi";
import { MetricCard } from "@/dashboard/components/dashboard/MetricCard";
import { PageHeader } from "@/dashboard/components/dashboard/PageHeader";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/dashboard-ui/card";

const stages = [
  { title: "Verify", detail: "Replay requests against the baseline and candidate.", icon: FlaskConical },
  { title: "Repair", detail: "Find interacting edits and recheck candidate repairs.", icon: GitPullRequest },
  { title: "Attest", detail: "Sign passing evidence and bind it to the change.", icon: ShieldCheck },
  { title: "Enforce", detail: "Require valid evidence before AppConfig deploys.", icon: LockKeyhole },
];

export default function Overview() {
  return (
    <>
      <PageHeader title="Overview" description="See what a configuration change would do before it reaches production." />
      <Card className="flagship">
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <VerdictBadge verdict="BLOCKED" />
            <EvidenceBadges simulated />
          </div>
          <CardTitle className="text-xl">Risky payment approvals</CardTitle>
          <CardDescription>Two interacting edits in a risk-policy refresh turned declines into approvals.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-4">
          <a className="dashboard-action" href="/evidence/?scenario=N1">Inspect evidence <ArrowRight size={16} aria-hidden="true" /></a>
          <a className="source-link" href="/playground/?preset=N1">Try the change <ArrowRight size={16} aria-hidden="true" /></a>
        </CardContent>
      </Card>

      <div className="metric-grid">
        <MetricCard label="Replay impact" value="37 / 2,000" detail="Payments changed from decline to approve" />
        <MetricCard label="Interacting edits" value="2" detail="One velocity rule and one fallback rule" />
        <MetricCard label="Changes kept after repair" value="153 / 154" detail="Passing re-verification after one edit was reverted" />
      </div>

      <Card>
        <CardHeader><CardTitle>How Kasauti works</CardTitle></CardHeader>
        <CardContent>
          <ol className="workflow-grid">
            {stages.map(({ title, detail, icon: Icon }) => (
              <li key={title}>
                <Icon size={19} aria-hidden="true" />
                <h2>{title}</h2>
                <p>{detail}</p>
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
    </>
  );
}
