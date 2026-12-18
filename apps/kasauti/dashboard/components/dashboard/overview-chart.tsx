"use client"

import { VerdictBadge } from "./evidence-ui"
import { Pie, PieChart } from "recharts"
import { Card, CardContent, CardTitle } from "@/dashboard-ui/card"
import n1 from "@/public/data/n1.json"

const impact = n1.verify.reasons.find((r) => r.id === "no-new-risky-approvals")
const repair = n1.repair.options[0]

export function OverviewChart() {
  if (impact?.requests == null) return null
  const rate = (impact.requests / impact.of) * 100
  const reverted = repair.of - repair.kept
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card>
        <CardContent className="flex h-full flex-col justify-between gap-4">
          <CardTitle>Replay impact</CardTitle>
          <div className="text-3xl font-semibold tracking-tight tabular-nums">
            {impact.requests}{" "}
            <span className="text-base font-normal text-muted-foreground">
              / {impact.of.toLocaleString("en-US")} requests
            </span>
          </div>
          <div
            className="h-2 overflow-hidden rounded-full bg-foreground/10"
            aria-hidden="true"
          >
            <div
              className="h-full bg-destructive"
              style={{ width: rate + "%" }}
            />
          </div>
          <p className="text-muted-foreground">
            {rate.toFixed(2)}% changed from decline to approve
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="flex h-full flex-wrap items-center justify-between gap-3">
          <div className="flex flex-col gap-4">
            <CardTitle>Passing repair</CardTitle>
            <div className="text-3xl font-semibold tracking-tight tabular-nums">
              {((100 * repair.kept) / repair.of).toFixed(1)}%
            </div>
            <p className="text-muted-foreground">
              {reverted} {reverted === 1 ? "edit" : "edits"} reverted ·{" "}
              <VerdictBadge verdict={repair.verdict} />
            </p>
          </div>
          <div className="relative">
            <PieChart width={126} height={126} accessibilityLayer={false}>
              <Pie
                dataKey="value"
                startAngle={90}
                endAngle={-270}
                innerRadius={47}
                outerRadius={57}
                stroke="none"
                isAnimationActive={false}
                data={[
                  { value: repair.kept, fill: "var(--foreground)" },
                  { value: reverted, fill: "var(--border)" },
                ]}
              />
            </PieChart>
            <div className="absolute inset-0 grid place-content-center text-center text-xs text-muted-foreground">
              <strong className="text-sm text-foreground">
                {repair.kept} / {repair.of}
              </strong>{" "}
              edits kept
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
