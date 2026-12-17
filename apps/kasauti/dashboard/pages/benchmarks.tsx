import { gates, totals, percent } from "@/lib/benchmark-data"
import { BenchmarkChart } from "@/dashboard/components/dashboard/benchmark-chart"
import {
  EvidenceBadges,
  SourceLink,
} from "@/dashboard/components/dashboard/evidence-ui"
import { MetricCard } from "@/dashboard/components/dashboard/metric-card"
import { PageHeader } from "@/dashboard/components/dashboard/page-header"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/dashboard-ui/card"
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/dashboard-ui/table"

const source = "https://github.com/Pradyuman-aviator/Kasauti/blob/4a69bc68/docs"
export default function Benchmarks() {
  return (
    <>
      <PageHeader
        title="Benchmarks"
        description="Compare detection and false blocks across gates, then inspect the larger stress run."
      />
      <Card>
        <CardHeader>
          <CardTitle>Replay comparison</CardTitle>
          <CardDescription>
            Development set, seed 0. Each gate saw 200 requests. Ground truth
            used a separate 3,000-request replay.
          </CardDescription>
          <EvidenceBadges simulated />
        </CardHeader>
        <CardContent className="flex flex-col gap-6">
          <BenchmarkChart data={gates} />
          <Table
            className="benchmark-table max-sm:text-xs"
            scrollLabel="Replay benchmark results"
          >
            <TableCaption>140 generated config mutations</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">Gate</TableHead>
                <TableHead scope="col" className="text-right whitespace-normal">
                  Harmful blocked
                </TableHead>
                <TableHead scope="col" className="text-right whitespace-normal">
                  Harmless blocked
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {gates.map(({ name, harmful, harmless }) => (
                <TableRow key={name}>
                  <th
                    scope="row"
                    className={
                      name === "Kasauti"
                        ? "p-2 text-left font-semibold"
                        : "p-2 text-left text-muted-foreground"
                    }
                  >
                    {name}
                  </th>
                  <TableCell className="text-right tabular-nums">
                    {harmful} / {totals.harmful}
                    <span className="block text-xs text-muted-foreground">
                      {percent(harmful, totals.harmful)}
                    </span>
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {harmless} / {totals.harmless}
                    <span className="block text-xs text-muted-foreground">
                      {percent(harmless, totals.harmless)}
                    </span>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <SourceLink href={`${source}/bench.md`}>
            Replay benchmark methodology
          </SourceLink>
        </CardContent>
      </Card>
      <section className="flex flex-col gap-4" aria-labelledby="stress-heading">
        <div>
          <h2 id="stress-heading" className="font-semibold">
            Stress run
          </h2>
          <p className="text-sm text-muted-foreground">
            13,000 scenarios. Same-seed rerun after fixes, measured on simulated
            inputs.
          </p>
        </div>
        <div className="metric-grid">
          <MetricCard
            label="Harmful configs missed"
            value="3 / 5,194"
            detail="Random config edits compared with an independent oracle"
          />
          <MetricCard
            label="Harmless configs blocked"
            value="908 / 4,806"
            detail="Random config edits that the oracle judged harmless"
          />
          <MetricCard
            label="Gate cases handled correctly"
            value="2,000 / 2,000"
            detail="Randomized gate cases and legitimate controls"
          />
        </div>
        <SourceLink href={`${source}/stress10k.md`}>
          Stress report and false-block breakdown
        </SourceLink>
      </section>
    </>
  )
}
