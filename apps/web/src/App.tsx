import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  FileJson,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type {
  DashboardFixtures,
  GateKey,
  PaymentScenarioRecord,
  S6Record,
} from "@/types";

const GATE_META: Record<
  GateKey,
  { label: string; title: string; jsonPath: string; simulated: boolean }
> = {
  N1: {
    label: "N1",
    title: "Payment Policy — Risky Approvals",
    jsonPath: "/data/n1.json",
    simulated: true,
  },
  N2: {
    label: "N2",
    title: "Payment Policy — Secondary Gate",
    jsonPath: "/data/n2.json",
    simulated: true,
  },
  S6: {
    label: "S6",
    title: "Empty Selector vs Passing Control",
    jsonPath: "/data/s6.json",
    simulated: false,
  },
};

function verdictVariant(
  verdict: string
): "destructive" | "secondary" | "outline" {
  if (verdict === "BLOCKED") return "destructive";
  if (verdict === "PASS") return "secondary";
  return "outline";
}

function EvidenceBadges({ simulated }: { simulated: boolean }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Badge variant="outline">MEASURED</Badge>
      {simulated ? <Badge variant="secondary">SIMULATED</Badge> : null}
    </div>
  );
}

function PaymentGateDetail({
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
        <CardHeader className="flex flex-row items-start justify-between gap-4">
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-2">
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
          <div className="flex items-center gap-2">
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

function S6GateDetail({ record }: { record: S6Record }) {
  const sides = [
    { key: "bad", label: "Empty Selector (Blocked)", data: record.bad },
    { key: "ok", label: "Passing Control", data: record.ok },
  ] as const;

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <CardTitle>{GATE_META.S6.title}</CardTitle>
            <Badge variant={verdictVariant(record.bad.verdict)}>
              {record.bad.verdict}
            </Badge>
          </div>
          <CardDescription>
            Both bars use the full inventory ({record.ok.inventory_size.toLocaleString()}) as their scale.
          </CardDescription>
        </div>
        <div className="flex items-center gap-2">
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
          const pct = Math.min(
            100,
            Math.max(1, (data.effect / data.inventory_size) * 100)
          );
          return (
            <div key={key} className="flex flex-col gap-2">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium">{label}</span>
                <div className="flex items-center gap-2">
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
                      ? "h-full rounded-full bg-destructive transition-all duration-300 ease-out motion-reduce:transition-none"
                      : "h-full rounded-full bg-primary transition-all duration-300 ease-out motion-reduce:transition-none"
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

export function App() {
  const [selectedGate, setSelectedGate] = useState<GateKey>("N1");
  const [fixtures, setFixtures] = useState<DashboardFixtures | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadFixtures = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [n1Res, n2Res, s6Res] = await Promise.all([
        fetch("/data/n1.json"),
        fetch("/data/n2.json"),
        fetch("/data/s6.json"),
      ]);
      if (!n1Res.ok || !n2Res.ok || !s6Res.ok) {
        throw new Error("Failed to load one or more fixture files.");
      }
      const [N1, N2, S6] = await Promise.all([
        n1Res.json(),
        n2Res.json(),
        s6Res.json(),
      ]);
      setFixtures({ N1, N2, S6 });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load dashboard fixtures."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadFixtures();
  }, [loadFixtures]);

  const handleRowKeyDown = (
    e: React.KeyboardEvent<HTMLTableRowElement>,
    gate: GateKey
  ) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      setSelectedGate(gate);
    }
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col gap-6 px-4 py-8">
      <header className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <ShieldAlert className="text-primary" />
            <h1 className="text-2xl font-semibold tracking-tight">
              Kasauti Evidence Dashboard
            </h1>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadFixtures()}
            disabled={loading}
          >
            <RefreshCw data-icon="inline-start" />
            Refresh
          </Button>
        </div>
        <p className="text-sm text-muted-foreground">
          Select a gate row with a click, tap, or Enter.{" "}
          <strong>MEASURED</strong> marks counts from runs; payment scenarios
          are <strong>SIMULATED</strong>.
        </p>
      </header>

      <Separator />

      {error ? (
        <Alert variant="destructive">
          <AlertCircle />
          <AlertTitle>Failed to load evidence fixtures</AlertTitle>
          <AlertDescription className="flex items-center justify-between gap-4">
            <span>{error}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadFixtures()}
            >
              Retry
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}

      {loading ? (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : fixtures ? (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Gate Summary</CardTitle>
              <CardDescription>
                Recorded verification gates across payment and inventory
                controls
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Gate</TableHead>
                    <TableHead>Scenario</TableHead>
                    <TableHead>Evidence</TableHead>
                    <TableHead className="text-right">Verdict</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(["N1", "N2", "S6"] as const).map((gate) => {
                    const verdict =
                      gate === "S6"
                        ? fixtures.S6.bad.verdict
                        : fixtures[gate].verify.verdict;
                    const isSelected = selectedGate === gate;
                    return (
                      <TableRow
                        key={gate}
                        tabIndex={0}
                        aria-selected={isSelected}
                        data-state={isSelected ? "selected" : undefined}
                        onClick={() => setSelectedGate(gate)}
                        onKeyDown={(e: React.KeyboardEvent<HTMLTableRowElement>) =>
                          handleRowKeyDown(e, gate)
                        }
                        className="cursor-pointer transition-colors duration-150 ease-out motion-reduce:transition-none"
                      >
                        <TableCell className="font-mono font-semibold">
                          {gate}
                        </TableCell>
                        <TableCell>{GATE_META[gate].title}</TableCell>
                        <TableCell>
                          <EvidenceBadges simulated={GATE_META[gate].simulated} />
                        </TableCell>
                        <TableCell className="text-right">
                          <Badge variant={verdictVariant(verdict)}>
                            {verdict}
                          </Badge>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          <Tabs
            value={selectedGate}
            onValueChange={(v: string) => setSelectedGate(v as GateKey)}
          >
            <TabsList>
              <TabsTrigger value="N1">N1</TabsTrigger>
              <TabsTrigger value="N2">N2</TabsTrigger>
              <TabsTrigger value="S6">S6</TabsTrigger>
            </TabsList>
            <TabsContent value="N1">
              <PaymentGateDetail gate="N1" record={fixtures.N1} />
            </TabsContent>
            <TabsContent value="N2">
              <PaymentGateDetail gate="N2" record={fixtures.N2} />
            </TabsContent>
            <TabsContent value="S6">
              <S6GateDetail record={fixtures.S6} />
            </TabsContent>
          </Tabs>
        </>
      ) : null}
    </main>
  );
}

export default App;
