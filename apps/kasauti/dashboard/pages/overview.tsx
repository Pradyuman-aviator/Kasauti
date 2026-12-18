import { ReviewCard } from "@/dashboard/features/evidence/review-card"
import Link from "next/link"
import { ArrowRight } from "@/lib/icons"
import { Action } from "@/components/shared/navigation"
import { demo, evidenceFor } from "@/lib/routes"
import {
  EvidenceBadges,
  VerdictBadge,
} from "@/dashboard/components/dashboard/evidence-ui"

import { OverviewChart } from "@/dashboard/components/dashboard/overview-chart"
import { PageHeader } from "@/dashboard/components/dashboard/page-header"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/dashboard-ui/table"
import { gates, GATE_META } from "@/dashboard/features/evidence/scenarios"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/dashboard-ui/card"

import n1 from "@/public/data/n1.json"
import n2 from "@/public/data/n2.json"
import s6 from "@/public/data/s6.json"

const verdicts = {
  N1: n1.verify.verdict,
  N2: n2.verify.verdict,
  S6: s6.bad.verdict,
}

export default function Overview() {
  return (
    <>
      <PageHeader
        title="Overview"
        description="Featured replay · N1 payment policy"
      />
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-5">
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <VerdictBadge verdict={verdicts.N1} />
              <EvidenceBadges simulated />
              <span className="font-mono text-xs text-muted-foreground">
                N1 · v{n1.verify.versions.baseline} → v
                {n1.verify.versions.candidate}
              </span>
            </div>
            <CardTitle className="text-xl">Risky payment approvals</CardTitle>
            <CardDescription>
              Two interacting policy edits turned payment declines into
              approvals.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <Action variant="outline" href={demo}>
              Try the change
            </Action>
            <Action href={evidenceFor("N1")}>
              Inspect evidence <ArrowRight aria-hidden />
            </Action>
          </div>
        </CardContent>
      </Card>
      <ReviewCard />
      <OverviewChart />
      <Card>
        <CardHeader>
          <CardTitle>Recorded scenarios</CardTitle>
          <CardDescription>
            Measured results on simulated payments and inventory.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Table className="scenario-table" scrollLabel="Recorded scenarios">
            <TableHeader>
              <TableRow>
                <TableHead scope="col">Scenario</TableHead>
                <TableHead scope="col">Verdict</TableHead>
                <TableHead scope="col">Evidence</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {gates.map((gate) => (
                <TableRow key={gate}>
                  <th scope="row" className="p-2 text-left font-medium">
                    {gate} · {GATE_META[gate].title}
                  </th>
                  <TableCell>
                    <VerdictBadge verdict={verdicts[gate]} />
                  </TableCell>
                  <TableCell>
                    <Link
                      className="source-link"
                      href={evidenceFor(gate)}
                      aria-label={`Inspect ${gate} evidence`}
                    >
                      Inspect <ArrowRight size={14} aria-hidden="true" />
                    </Link>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </>
  )
}
