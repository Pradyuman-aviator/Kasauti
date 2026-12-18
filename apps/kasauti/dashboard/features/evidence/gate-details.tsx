import { CopyButton } from "@/components/shared/copy-button"
import { RepairList } from "@/components/shared/repair-list"
import { Down } from "@/lib/icons"
import {
  EvidenceBadges,
  SourceLink,
  VerdictBadge,
} from "@/dashboard/components/dashboard/evidence-ui"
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
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/dashboard-ui/table"
import type { PaymentScenarioRecord, S6Record } from "@/types"
import { GATE_META } from "./scenarios"

export function PaymentGateDetail({
  gate,
  record,
}: {
  gate: "N1" | "N2"
  record: PaymentScenarioRecord
}) {
  const { verify, repair } = record
  const reasons = verify.reasons ?? []
  const options = repair?.options ?? []

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader className="flex flex-col items-start justify-between gap-4 xl:flex-row">
          <div className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>{GATE_META[gate].title}</CardTitle>
              <VerdictBadge verdict={verify.verdict} />
            </div>
            <CardDescription>
              {verify.stage === "pre-deploy" ? "Pre-deploy" : verify.stage} ·
              Baseline v{verify.versions.baseline} → Candidate v
              {verify.versions.candidate}
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <EvidenceBadges simulated={GATE_META[gate].simulated} />
            <SourceLink href={GATE_META[gate].jsonPath}>View JSON</SourceLink>
          </div>
        </CardHeader>
        <CardContent>
          {reasons
            .filter((r) => r.kind === "contract")
            .map((reason) => (
              <p key={reason.id} className="mb-4 font-medium">
                {reason.requests?.toLocaleString("en-US") ?? "-"} of{" "}
                {reason.of.toLocaleString("en-US")} requests{" "}
                {gate === "N1"
                  ? "changed from decline to approve."
                  : "exceeded the 3% fee limit."}
              </p>
            ))}
          {!reasons.length && <p>No blocking reasons recorded.</p>}
          <details className="reason-details">
            <summary className="flex cursor-pointer items-center gap-2 text-sm font-medium">
              <Down size={16} aria-hidden /> Verification details (
              {reasons.length})
            </summary>
            <div className="my-4 flex flex-wrap items-center gap-2">
              <span className="text-muted-foreground">Run ID</span>
              <code className="wrap-anywhere">{verify.run_id}</code>
              <CopyButton label="run ID" value={verify.run_id} />
            </div>
            {reasons.length > 0 && (
              <>
                <Table className="reason-table">
                  <TableHeader>
                    <TableRow>
                      {[
                        "Kind",
                        "Rule or field",
                        "Transition",
                        "Requests",
                        "Effect",
                      ].map((label) => (
                        <TableHead scope="col" key={label}>
                          {label}
                        </TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {reasons.map((r) => (
                      <TableRow
                        key={JSON.stringify([
                          r.id,
                          r.field,
                          r.from,
                          r.to,
                          r.effect,
                        ])}
                      >
                        <TableCell data-label="Kind" className="capitalize">
                          {r.kind}
                        </TableCell>
                        <TableCell data-label="Rule or field">
                          <code className="text-xs">
                            {r.id ?? r.field ?? "-"}
                          </code>
                        </TableCell>
                        <TableCell data-label="Transition">
                          {r.from && r.to && r.from !== r.to
                            ? r.from + " → " + r.to
                            : (r.from ?? "-")}
                        </TableCell>
                        <TableCell data-label="Requests">
                          {r.requests ?? r.count ?? "-"} /{" "}
                          {r.of.toLocaleString("en-US")}
                        </TableCell>
                        <TableCell data-label="Effect">
                          <VerdictBadge verdict={r.effect} />
                          {r.why && (
                            <p className="mt-1 text-xs text-muted-foreground">
                              {r.why}
                            </p>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                <p className="mt-3 text-xs text-muted-foreground">
                  One request can appear in several reasons. Counts may overlap.
                </p>
              </>
            )}
          </details>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Repair options</CardTitle>
          <CardDescription>
            Recorded re-verification results for {gate}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <RepairList options={options} />
        </CardContent>
      </Card>
    </div>
  )
}

export function S6GateDetail({ record }: { record: S6Record }) {
  const inventory = Math.max(
    record.bad.inventory_size,
    record.ok.inventory_size
  )
  const sides = [
    { key: "bad", label: "Empty Selector (Blocked)", data: record.bad },
    { key: "ok", label: "Passing Control", data: record.ok },
  ] as const

  return (
    <Card>
      <CardHeader className="flex flex-col items-start justify-between gap-4 xl:flex-row">
        <div className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>{GATE_META.S6.title}</CardTitle>
            <VerdictBadge verdict={record.bad.verdict} />
          </div>
          <CardDescription>
            Both bars use the full inventory (
            {inventory.toLocaleString("en-US")}) as their scale.
          </CardDescription>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <EvidenceBadges simulated={GATE_META.S6.simulated} />
          <SourceLink href={GATE_META.S6.jsonPath}>View JSON</SourceLink>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {sides.map(({ key, label, data }) => {
          const pct = Math.min(
            100,
            Math.max(0, inventory ? (data.effect / inventory) * 100 : 0)
          )
          return (
            <div key={key} className="flex flex-col gap-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="font-medium">{label}</span>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-muted-foreground tabular-nums">
                    {data.effect.toLocaleString("en-US")} /{" "}
                    {data.inventory_size.toLocaleString("en-US")}
                  </span>
                  <VerdictBadge verdict={data.verdict} />
                </div>
              </div>
              <div className="h-2.5 w-full overflow-hidden rounded-full bg-muted">
                <div
                  className={
                    data.verdict === "BLOCKED"
                      ? "h-full rounded-full bg-destructive"
                      : "h-full rounded-full bg-primary"
                  }
                  style={{ width: `${pct}%` }}
                />
              </div>
              <p className="text-xs text-muted-foreground">{data.message}</p>
            </div>
          )
        })}
      </CardContent>
    </Card>
  )
}
