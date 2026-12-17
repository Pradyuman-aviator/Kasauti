import { ArrowRight, FlaskConical, GitPullRequest, LockKeyhole, ShieldCheck } from "lucide-react";
import { EvidenceBadges, VerdictBadge } from "@/dashboard/components/dashboard/EvidenceUi";
import { MetricCard } from "@/dashboard/components/dashboard/MetricCard";
import { PageHeader } from "@/dashboard/components/dashboard/PageHeader";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/dashboard-ui/table";
import { gates, GATE_META } from "@/dashboard/features/evidence/scenarios";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/dashboard-ui/card";

import n1 from "@/public/data/n1.json";
import n2 from "@/public/data/n2.json";
import s6 from "@/public/data/s6.json";

const verdicts = { N1: n1.verify.verdict, N2: n2.verify.verdict, S6: s6.bad.verdict };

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
      <div className="metric-grid">
        <MetricCard label="Candidate verdict" value={verdicts.N1} detail="N1 · Baseline v42 → candidate v43" />
        <MetricCard label="Replay impact" value="37 / 2,000" detail="Payments changed from decline to approve" />
        <MetricCard label="Changes kept after repair" value="152 / 154" detail="Passing re-verification after the two interacting edits were reverted" />
      </div>
      <Card className="flagship">
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <VerdictBadge verdict={verdicts.N1} />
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



      <Card>
        <CardHeader>
          <CardTitle>Recorded scenarios</CardTitle>
          <CardDescription>Measured results on simulated payments and inventory.</CardDescription>
        </CardHeader>
        <CardContent>
          <Table scrollLabel="Recorded scenarios">
            <TableHeader><TableRow>
              <TableHead scope="col">Scenario</TableHead>
              <TableHead scope="col">Candidate verdict</TableHead>
              <TableHead scope="col">Evidence</TableHead>
            </TableRow></TableHeader>
            <TableBody>{gates.map((gate) => (
              <TableRow key={gate}>
                <th scope="row" className="p-2 text-left font-medium">{gate} · {GATE_META[gate].title}</th>
                <TableCell><VerdictBadge verdict={verdicts[gate]} /></TableCell>
                <TableCell><a className="source-link" href={`/evidence/?scenario=${gate}`} aria-label={`Inspect ${gate} evidence`}>Inspect <ArrowRight size={14} aria-hidden="true" /></a></TableCell>
              </TableRow>
            ))}</TableBody>
          </Table>
        </CardContent>
      </Card>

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
