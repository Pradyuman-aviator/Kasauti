import { Suspense, use, useState, useTransition } from "react";
import { RefreshCw } from "lucide-react";
import { ErrorPanel, LoadingPanel } from "@/dashboard/components/dashboard/LoadState";
import { PageHeader } from "@/dashboard/components/dashboard/PageHeader";
import { VerdictBadge } from "@/dashboard/components/dashboard/EvidenceUi";
import { Button } from "@/dashboard-ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/dashboard-ui/tabs";
import { PaymentGateDetail, S6GateDetail } from "@/dashboard/features/evidence/GateDetails";
import { gates, GATE_META } from "@/dashboard/features/evidence/scenarios";
import { loadEvidence } from "@/dashboard/features/evidence/loadEvidence";
import type { GateKey } from "@/types";

const initialEvidence = loadEvidence();

function initialGate() {
  const scenario = new URLSearchParams(location.search).get("scenario");
  return gates.find((gate) => gate === scenario) ?? "N1";
}

export default function Evidence() {
  const [selectedGate, setSelectedGate] = useState(initialGate);
  const [evidence, setEvidence] = useState(initialEvidence);
  const [refreshing, startRefresh] = useTransition();

  function refresh() {
    startRefresh(() => setEvidence(loadEvidence()));
  }

  function selectGate(gate: GateKey) {
    setSelectedGate(gate);
    const url = new URL(location.href);
    url.searchParams.set("scenario", gate);
    history.replaceState(null, "", url);
  }

  return (
    <>
      <PageHeader
        title="Evidence"
        description="Inspect recorded verdicts, blocking reasons, and re-verified repairs."
        action={<Button variant="outline" onClick={refresh} disabled={refreshing}>
          <RefreshCw data-icon="inline-start" /> {refreshing ? "Refreshing…" : "Refresh evidence"}
        </Button>}
      />
      <Suspense fallback={<LoadingPanel message="Loading evidence records" />}>
        <EvidenceContent evidence={evidence} selectedGate={selectedGate} onSelect={selectGate} onRetry={refresh} />
      </Suspense>
    </>
  );
}

function EvidenceContent({ evidence, selectedGate, onSelect, onRetry }: {
  evidence: ReturnType<typeof loadEvidence>;
  selectedGate: GateKey;
  onSelect: (gate: GateKey) => void;
  onRetry: () => void;
}) {
  const state = use(evidence);
  if (state.status === "error") {
    return <ErrorPanel title="Evidence could not be loaded" message={state.message} onRetry={onRetry} />;
  }

  return (
    <Tabs
      orientation="vertical"
      value={selectedGate}
      onValueChange={(value) => {
        const gate = gates.find((item) => item === value);
        if (gate) onSelect(gate);
      }}
      className="evidence-layout"
    >
      <TabsList aria-label="Recorded scenarios" className="scenario-list">
        {gates.map((gate) => (
          <TabsTrigger key={gate} value={gate} className="scenario-tab">
            <span className="flex w-full items-center justify-between gap-2">
              <span className="font-mono text-xs">{gate}</span>
              <VerdictBadge verdict={gate === "S6" ? state.fixtures.S6.bad.verdict : state.fixtures[gate].verify.verdict} />
            </span>
            <span>{GATE_META[gate].title}</span>
          </TabsTrigger>
        ))}
      </TabsList>
      <TabsContent value="N1" className="min-w-0"><PaymentGateDetail gate="N1" record={state.fixtures.N1} /></TabsContent>
      <TabsContent value="N2" className="min-w-0"><PaymentGateDetail gate="N2" record={state.fixtures.N2} /></TabsContent>
      <TabsContent value="S6" className="min-w-0"><S6GateDetail record={state.fixtures.S6} /></TabsContent>
    </Tabs>
  );
}
