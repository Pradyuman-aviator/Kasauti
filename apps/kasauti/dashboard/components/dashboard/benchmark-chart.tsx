"use client"

import { totals, rate } from "@/lib/benchmark-data"
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

export interface GateDatum {
  name: string
  harmful: number
  harmless: number
}

interface BenchmarkChartProps {
  data: GateDatum[]
}

function CustomTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean
  payload?: {
    name: string
    value: number
    dataKey: "harmful" | "harmless"
    payload: { counts: GateDatum }
  }[]
  label?: string
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="max-w-56 rounded-lg border border-border/80 bg-card px-3 py-2 text-xs text-card-foreground shadow-sm">
      <div className="mb-1.5 font-medium text-foreground">{label}</div>
      <div className="space-y-1 font-mono tabular-nums">
        {payload.map((entry) => (
          <div
            key={entry.dataKey}
            className="flex flex-wrap items-center justify-between gap-1"
          >
            <span className="text-muted-foreground">
              {entry.dataKey === "harmful"
                ? "Harmful blocked"
                : "Harmless blocked"}
            </span>
            <span className="font-semibold text-foreground">
              {entry.payload.counts[entry.dataKey]} / {totals[entry.dataKey]} ·{" "}
              {entry.value.toFixed(1)}%
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function BenchmarkChart({ data }: BenchmarkChartProps) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-2">
          <span
            className="size-2.5 rounded-[2px] bg-foreground"
            aria-hidden="true"
          />
          <span>Harmful blocked · higher is better</span>
        </span>
        <span className="inline-flex items-center gap-2">
          <span
            className="size-2.5 rounded-[2px]"
            style={{
              background:
                "color-mix(in oklab, var(--foreground) 52%, transparent)",
            }}
            aria-hidden="true"
          />
          <span>Harmless blocked · lower is better</span>
        </span>
      </div>

      <div className="h-[310px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            layout="vertical"
            data={data.map(({ name, harmful, harmless }) => ({
              name,
              counts: { harmful, harmless },
              harmful: rate(harmful, totals.harmful),
              harmless: rate(harmless, totals.harmless),
            }))}
            margin={{ top: 0, right: 22, left: 0, bottom: 0 }}
            barGap={4}
          >
            <CartesianGrid
              horizontal={false}
              strokeDasharray="3 3"
              stroke="color-mix(in oklab, var(--foreground) 12%, transparent)"
            />
            <XAxis
              type="number"
              domain={[0, 100]}
              ticks={[0, 50, 100]}
              tickFormatter={(v) => v + "%"}
              tickLine={false}
              axisLine={false}
              tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
              interval={0}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={102}
              interval={0}
              tickLine={false}
              axisLine={false}
              tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
            />
            <Tooltip
              cursor={{
                fill: "color-mix(in oklab, var(--foreground) 5%, transparent)",
              }}
              content={<CustomTooltip />}
            />
            <Bar
              dataKey="harmful"
              fill="var(--foreground)"
              radius={[0, 4, 4, 0]}
              maxBarSize={13}
              isAnimationActive={false}
            />
            <Bar
              dataKey="harmless"
              fill="color-mix(in oklab, var(--foreground) 52%, transparent)"
              radius={[0, 4, 4, 0]}
              maxBarSize={13}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
