import { EvidenceBadges, SourceLink } from "@/dashboard/components/dashboard/EvidenceUi";
import { MetricCard } from "@/dashboard/components/dashboard/MetricCard";
import { PageHeader } from "@/dashboard/components/dashboard/PageHeader";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/dashboard-ui/card";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/dashboard-ui/table";

const source = "https://github.com/Pradyuman-aviator/Kasauti/blob/b0f4be52/docs";
const gates = [
  { name: "Kasauti", harmful: 42, harmless: 8 },
  { name: "JSON Schema", harmful: 10, harmless: 20 },
  { name: "Spec-only unit tests", harmful: 20, harmless: 20 },
  { name: "Historical invariants", harmful: 42, harmless: 28 },
  { name: "Crash-only replay", harmful: 10, harmless: 0 },
];

export default function Benchmarks() {
  return (
    <>
      <PageHeader title="Benchmarks" description="Compare detection and false blocks across gates, then inspect the larger stress run." />
      <Card>
        <CardHeader>
          <CardTitle>Replay comparison</CardTitle>
          <CardDescription>Development set, seed 0. Each gate saw 200 requests. Ground truth used a separate 3,000-request replay.</CardDescription>
          <EvidenceBadges simulated />
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="benchmark-bars" aria-hidden="true">
            <div className="benchmark-legend"><span>Harmful blocked / 42</span><span>Harmless blocked / 98</span></div>
            {gates.map(({name, harmful, harmless}) => (
              <div className="benchmark-series" key={name}>
                <span>{name}</span>
                <div><i style={{width: `${harmful / 42 * 100}%`}} /><i style={{width: `${harmless / 98 * 100}%`}} /></div>
              </div>
            ))}
          </div>
          <Table scrollLabel="Replay benchmark results">
            <TableCaption>140 generated config mutations</TableCaption>
            <TableHeader><TableRow>
              <TableHead scope="col">Gate</TableHead>
              <TableHead scope="col" className="text-right">Harmful blocked</TableHead>
              <TableHead scope="col" className="text-right">Harmless blocked</TableHead>
            </TableRow></TableHeader>
            <TableBody>
              {gates.map(({name, harmful, harmless}) => (
                <TableRow key={name}>
                  <th scope="row" className="p-2 text-left font-medium">{name}</th>
                  <TableCell className="text-right tabular-nums">{harmful} / 42</TableCell>
                  <TableCell className="text-right tabular-nums">{harmless} / 98</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <SourceLink href={`${source}/bench.md`}>Replay benchmark methodology</SourceLink>
        </CardContent>
      </Card>
      <section className="flex flex-col gap-4" aria-labelledby="stress-heading">
        <div>
          <h2 id="stress-heading" className="font-semibold">Stress run</h2>
          <p className="text-sm text-muted-foreground">13,000 scenarios. Same-seed rerun after fixes, measured on simulated inputs.</p>
        </div>
        <div className="metric-grid">
          <MetricCard label="Harmful configs missed" value="5 / 5,195" detail="Random config edits compared with an independent oracle" />
          <MetricCard label="Harmless configs blocked" value="907 / 4,805" detail="Random config edits that the oracle judged harmless" />
          <MetricCard label="Gate cases handled correctly" value="2,000 / 2,000" detail="Randomized gate cases and legitimate controls" />
        </div>
        <SourceLink href={`${source}/stress10k.md`}>Stress report and false-block breakdown</SourceLink>
      </section>
    </>
  );
}
