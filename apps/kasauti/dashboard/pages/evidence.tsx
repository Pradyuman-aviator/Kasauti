import { Suspense, use, useState, useTransition } from "react"
import { useSearchParams, useRouter } from "next/navigation"
import {
  ErrorPanel,
  LoadingPanel,
} from "@/dashboard/components/dashboard/load-state"
import { PageHeader } from "@/dashboard/components/dashboard/page-header"

import { Button } from "@/dashboard-ui/button"

import {
  PaymentGateDetail,
  S6GateDetail,
} from "@/dashboard/features/evidence/gate-details"
import { gates, GATE_META } from "@/dashboard/features/evidence/scenarios"
import { loadEvidence } from "@/dashboard/features/evidence/load-evidence"
import type { GateKey } from "@/types"

export default function Evidence() {
  const router = useRouter()
  const params = useSearchParams()
  const selectedGate = gates.find((g) => g === params.get("scenario")) ?? "N1"
  const [evidence, setEvidence] = useState(loadEvidence)
  const [refreshing, startRefresh] = useTransition()

  function refresh() {
    startRefresh(() => setEvidence(loadEvidence()))
  }

  function selectGate(gate: GateKey) {
    const url = new URL(location.href)
    url.searchParams.set("scenario", gate)
    router.push(url.pathname + url.search, { scroll: false })
  }

  return (
    <>
      <PageHeader
        title="Evidence"
        description="Inspect recorded verdicts, blocking reasons, and re-verified repairs."
        action={
          <Button
            aria-live="polite"
            variant="outline"
            onClick={refresh}
            disabled={refreshing}
          >
            {refreshing ? "Refreshing…" : "Refresh evidence"}
          </Button>
        }
      />
      <Suspense fallback={<LoadingPanel message="Loading evidence records" />}>
        <EvidenceContent
          evidence={evidence}
          selectedGate={selectedGate}
          onSelect={selectGate}
          onRetry={refresh}
        />
      </Suspense>
    </>
  )
}

function EvidenceContent({
  evidence,
  selectedGate,
  onSelect,
  onRetry,
}: {
  evidence: ReturnType<typeof loadEvidence>
  selectedGate: GateKey
  onSelect: (gate: GateKey) => void
  onRetry: () => void
}) {
  const state = use(evidence)
  if (state.status === "error") {
    return (
      <ErrorPanel
        title="Evidence could not be loaded"
        message={state.message}
        onRetry={onRetry}
      />
    )
  }

  return (
    <div className="evidence-layout">
      <label className="grid gap-2 text-sm font-medium lg:hidden">
        Scenario
        <select
          value={selectedGate}
          onChange={(e) => onSelect(e.target.value as GateKey)}
          className="h-9 w-full min-w-0 rounded-lg border bg-card px-2"
        >
          {gates.map((g) => (
            <option key={g} value={g}>
              {g} · {GATE_META[g].title}
            </option>
          ))}
        </select>
      </label>
      <nav
        aria-label="Recorded scenarios"
        className="hidden flex-col gap-1 lg:flex"
      >
        <p className="p-2 text-xs font-medium text-muted-foreground">
          Scenarios
        </p>
        {gates.map((g) => (
          <Button
            key={g}
            className="w-full justify-start"
            variant={selectedGate === g ? "secondary" : "ghost"}
            aria-pressed={selectedGate === g}
            onClick={() => {
              if (selectedGate !== g) onSelect(g)
            }}
          >
            <span className="font-mono text-xs">{g}</span>
            {GATE_META[g].title}
          </Button>
        ))}
      </nav>
      <div className="min-w-0" key={selectedGate}>
        {selectedGate === "S6" ? (
          <S6GateDetail record={state.fixtures.S6} />
        ) : (
          <PaymentGateDetail
            gate={selectedGate}
            record={state.fixtures[selectedGate]}
          />
        )}
      </div>
    </div>
  )
}
