import { CheckCircle2, ExternalLink, FileJson } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { PaymentScenarioRecord, S6Record } from "@/types";
import { GATE_META } from "./gates";

export function verdictVariant(
  verdict: string
): "destructive" | "secondary" | "outline" {
  if (verdict === "BLOCKED") return "destructive";
  if (verdict === "PASS") return "secondary";
  return "outline";
}

export function EvidenceBadges({ simulated }: { simulated: boolean }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Badge variant="outline">MEASURED</Badge>
      {simulated ? <Badge variant="secondary">SIMULATED</Badge> : null}
    </div>
  );
}

export function PaymentGateDetail({
  gate,
  record,
}: {
  gate: "N1" | "N2";
  record: PaymentScenarioRecord;
}) {
  const { verify, repair } = record;
  const reasons = verify.reasons ?? [];
  const options = repair?.options ?? [];

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader className="flex flex-col items-start justify-between gap-4 lg:flex-row">
          <div className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>{GATE_META[gate].title}</CardTitle>
              <Badge variant={verdictVariant(verify.verdict)}>
                {verify.verdict}
              </Badge>
            </div>
            <CardDescription>
              Run {verify.run_id} · Stage {verify.stage} · Baseline v
              {verify.versions.baseline} → Candidate v{verify.versions.candidate}
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <EvidenceBadges simulated={GATE_META[gate].simulated} />
            <Button
              variant="outline"
              size="sm"
              render={
                <a
                  href={GATE_META[gate].jsonPath}
                  target="_blank"
                  rel="noreferrer"
                />
              }
            >
              <FileJson data-icon="inline-start" />
              View JSON
              <ExternalLink data-icon="inline-end" />
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {reasons.length === 0 ? (
            <Empty>
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <CheckCircle2 />
                </EmptyMedia>
                <EmptyTitle>No blocking reasons recorded</EmptyTitle>
                <EmptyDescription>
                  All evaluated requests passed without contract or behaviour
                  violations.
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Kind</TableHead>
                  <TableHead>Rule / Field</TableHead>
                  <TableHead>Transition</TableHead>
                  <TableHead className="text-right">Measured Count</TableHead>
                  <TableHead>Effect</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {reasons.map((r, idx) => {
                  const count = r.requests ?? r.count ?? 0;
                  return (
                    <TableRow
                      key={`${r.kind}-${r.id ?? r.field ?? idx}`}
                      className="transition-colors duration-150 ease-out motion-reduce:transition-none"
                    >
                      <TableCell className="font-medium capitalize">
                        {r.kind}
                      </TableCell>
                      <TableCell className="font-mono text-xs">
                        {r.id ?? r.field ?? "—"}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {r.from && r.to ? `${r.from} → ${r.to}` : r.why ?? "—"}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {count.toLocaleString()} / {r.of.toLocaleString()}
                      </TableCell>
                      <TableCell>
                        <Badge variant={verdictVariant(r.effect)}>
                          {r.effect}
                        </Badge>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {options.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Repair Options</CardTitle>
            <CardDescription>
              Recorded candidate repairs for {gate}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {options.map((opt) => (
              <div
                key={opt.option}
                className="flex items-center justify-between rounded-md border p-3 transition-colors duration-150 ease-out hover:bg-muted/50 motion-reduce:transition-none"
              >
                <div className="flex flex-col gap-0.5">
                  <span className="text-sm font-medium">
                    Option {opt.option}
                    {opt.title ? `: ${opt.title}` : ""}
                  </span>
                  {opt.summary ? (
                    <span className="text-xs text-muted-foreground">
                      {opt.summary}
                    </span>
                  ) : null}
                </div>
                {opt.verdict ? (
                  <Badge variant={verdictVariant(opt.verdict)}>
                    {opt.verdict}
                  </Badge>
                ) : null}
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

export function S6GateDetail({ record }: { record: S6Record }) {
  const sides = [
    { key: "bad", label: "Empty Selector (Blocked)", data: record.bad },
    { key: "ok", label: "Passing Control", data: record.ok },
  ] as const;

  return (
    <Card>
      <CardHeader className="flex flex-col items-start justify-between gap-4 lg:flex-row">
        <div className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>{GATE_META.S6.title}</CardTitle>
            <Badge variant={verdictVariant(record.bad.verdict)}>
              {record.bad.verdict}
            </Badge>
          </div>
          <CardDescription>
            Both bars use the full inventory ({record.ok.inventory_size.toLocaleString()}) as their scale.
          </CardDescription>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <EvidenceBadges simulated={false} />
          <Button
            variant="outline"
            size="sm"
            render={
              <a href={GATE_META.S6.jsonPath} target="_blank" rel="noreferrer" />
            }
          >
            <FileJson data-icon="inline-start" />
            View JSON
            <ExternalLink data-icon="inline-end" />
          </Button>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {sides.map(({ key, label, data }) => {
          const pct = data.inventory_size > 0
            ? Math.min(100, Math.max(0, (data.effect / data.inventory_size) * 100))
            : 0;
          return (
            <div key={key} className="flex flex-col gap-2">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium">{label}</span>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="tabular-nums text-muted-foreground">
                    {data.effect.toLocaleString()} /{" "}
                    {data.inventory_size.toLocaleString()}
                  </span>
                  <Badge variant={verdictVariant(data.verdict)}>
                    {data.verdict}
                  </Badge>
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
          );
        })}
      </CardContent>
    </Card>
  );
}
