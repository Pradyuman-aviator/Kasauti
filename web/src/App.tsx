import { useState } from "react";
import { ArrowUpRight, Fingerprint, FlaskConical, RefreshCw, ShieldCheck, TriangleAlert } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PaymentGateDetail, S6GateDetail, verdictVariant } from "@/features/evidence/GateDetails";
import { GATE_META } from "@/features/evidence/gates";
import { useEvidence } from "@/features/evidence/useEvidence";

const gates = ["N1", "N2", "S6"] as const;

export function App() {
  const [gate, setGate] = useState("N1");
  const { state, refresh } = useEvidence();

  return (
    <>
      <header className="site-header">
        <div className="site-shell flex flex-wrap items-center justify-between gap-x-8 gap-y-3 py-4">
          <a href="/" className="inline-flex items-center gap-2.5 text-lg font-semibold tracking-tight">
            <span className="brand-mark"><ShieldCheck size={19} aria-hidden="true" /></span>
            Kasauti
          </a>
          <nav aria-label="Site" className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
            <a href="/" aria-current="page">Evidence</a>
            <a href="/playground/" className="site-link"><FlaskConical size={15} /> Playground</a>
            <a href="/verify/" className="site-link"><Fingerprint size={15} /> Verifier</a>
          </nav>
        </div>
      </header>
      <main className="site-shell dashboard">
        <section className="dashboard-intro" aria-labelledby="page-title">
          <div>
            <h1 id="page-title">Evidence dashboard</h1>
            <p>Inspect recorded verification gates, blocking reasons, and candidate repairs.</p>
          </div>
          <Button variant="outline" onClick={refresh} disabled={state.status === "loading"}>
            <RefreshCw data-icon="inline-start" />
            {state.status === "loading" ? "Loading evidence" : "Refresh evidence"}
          </Button>
        </section>

        {state.status === "error" && (
          <Alert variant="destructive" role="alert">
            <TriangleAlert />
            <AlertTitle>Evidence could not be loaded</AlertTitle>
            <AlertDescription className="flex flex-wrap items-center justify-between gap-3">
              <span>{state.message}</span>
              <Button variant="outline" size="sm" onClick={refresh}>Retry</Button>
            </AlertDescription>
          </Alert>
        )}

        {state.status === "loading" && (
          <div role="status" className="flex flex-col gap-5">
            <span className="sr-only">Loading evidence records</span>
            <div className="gate-grid">
              {gates.map((gate) => <Skeleton key={gate} className="h-32 rounded-xl motion-reduce:animate-none" />)}
            </div>
            <Skeleton className="h-64 rounded-xl motion-reduce:animate-none" />
          </div>
        )}

        {state.status === "ready" && (
          <Tabs value={gate} onValueChange={setGate} className="flex flex-col gap-5">
            <TabsList aria-label="Recorded gates" className="gate-grid h-auto w-full bg-transparent p-0">
              {gates.map((gate) => {
                const verdict = gate === "S6"
                  ? state.fixtures.S6.bad.verdict
                  : state.fixtures[gate].verify.verdict;
                return (
                  <TabsTrigger key={gate} value={gate} className="gate-tab h-auto">
                    <span className="flex w-full items-center justify-between gap-2">
                      <span className="font-mono text-xs text-muted-foreground">{gate}</span>
                      <Badge variant={verdictVariant(verdict)}>{verdict}</Badge>
                    </span>
                    <span className="text-left text-base font-semibold">{GATE_META[gate].title}</span>
                  </TabsTrigger>
                );
              })}
            </TabsList>
            <TabsContent value="N1"><PaymentGateDetail gate="N1" record={state.fixtures.N1} /></TabsContent>
            <TabsContent value="N2"><PaymentGateDetail gate="N2" record={state.fixtures.N2} /></TabsContent>
            <TabsContent value="S6"><S6GateDetail record={state.fixtures.S6} /></TabsContent>
          </Tabs>
        )}

        <footer className="dashboard-footer">
          <p><strong>Measured</strong> counts come from recorded runs. Payment scenarios are <strong>simulated</strong>.</p>
          <a href="/playground/" className="site-link">Open playground <ArrowUpRight size={15} /></a>
        </footer>
      </main>
    </>
  );
}

export default App;
