import {
  publishedReviews,
  featuredReview,
} from "@/dashboard/features/evidence/review-record"
import { reviewFor, evidenceFor } from "@/lib/routes"
import { Cloud } from "@/lib/icons"
import { ReviewViewer } from "@/dashboard/features/evidence/review-viewer"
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
  const runId = params.get("run")
  const [revision, setRevision] = useState(0)
  const [refreshing, startRefresh] = useTransition()

  function refresh() {
    startRefresh(() => setRevision((value) => value + 1))
  }

  function select(value: string) {
    const dest = gates.find((g) => g === value)
    router.push(dest ? evidenceFor(dest) : reviewFor(value), { scroll: false })
  }

  return (
    <>
      <PageHeader
        title="Evidence"
        description="Inspect recorded verdicts, AI reviews and re-verified repairs."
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
      <div className="evidence-layout">
        <label className="grid gap-2 text-sm font-medium lg:hidden">
          Evidence record
          <select
            value={runId ?? selectedGate}
            onChange={(e) => select(e.target.value)}
            className="h-9 w-full min-w-0 rounded-lg border bg-card px-2"
          >
            {runId !== null &&
              !publishedReviews.some((item) => item.id === runId) && (
                <option value={runId}>Unknown run</option>
              )}
            <optgroup label="AWS reviews">
              {publishedReviews.map((item) => (
                <option key={item.id} value={item.id}>
                  AI second review · {item.date}
                </option>
              ))}
            </optgroup>
            {gates.map((g) => (
              <option key={g} value={g}>
                {g} · {GATE_META[g].title}
              </option>
            ))}
          </select>
        </label>
        <nav
          aria-label="Evidence records"
          className="hidden flex-col gap-1 lg:flex"
        >
          <p className="p-2 text-xs font-medium text-muted-foreground">
            AWS reviews
          </p>
          <Button
            className="w-full justify-start"
            variant={runId === featuredReview.id ? "secondary" : "ghost"}
            aria-pressed={runId === featuredReview.id}
            onClick={() => select(featuredReview.id)}
          >
            <Cloud aria-hidden /> AI second review
          </Button>
          <p className="p-2 text-xs font-medium text-muted-foreground">
            Scenarios
          </p>
          {gates.map((g) => (
            <Button
              key={g}
              className="w-full justify-start"
              variant={
                runId === null && selectedGate === g ? "secondary" : "ghost"
              }
              aria-pressed={runId === null && selectedGate === g}
              onClick={() => {
                if (runId !== null || selectedGate !== g) select(g)
              }}
            >
              <span className="font-mono text-xs">{g}</span>
              {GATE_META[g].title}
            </Button>
          ))}
        </nav>
        <div className="min-w-0">
          {runId !== null ? (
            <ReviewViewer
              key={runId + ":" + revision}
              id={runId}
              retry={refresh}
            />
          ) : (
            <Scenario
              key={revision}
              selectedGate={selectedGate}
              onRetry={refresh}
            />
          )}
        </div>
      </div>
    </>
  )
}

function Scenario({
  selectedGate,
  onRetry,
}: {
  selectedGate: GateKey
  onRetry: () => void
}) {
  const [evidence] = useState(loadEvidence)
  return (
    <Suspense fallback={<LoadingPanel message="Loading evidence records" />}>
      <ScenarioDetail
        evidence={evidence}
        selectedGate={selectedGate}
        onRetry={onRetry}
      />
    </Suspense>
  )
}

function ScenarioDetail({
  selectedGate,
  onRetry,
  evidence,
}: {
  selectedGate: GateKey
  onRetry: () => void
  evidence: ReturnType<typeof loadEvidence>
}) {
  const state = use(evidence)
  if (state.status === "error")
    return (
      <ErrorPanel
        title="Evidence could not be loaded"
        message={state.message}
        onRetry={onRetry}
      />
    )
  return selectedGate === "S6" ? (
    <S6GateDetail record={state.fixtures.S6} />
  ) : (
    <PaymentGateDetail
      key={selectedGate}
      gate={selectedGate}
      record={state.fixtures[selectedGate]}
    />
  )
}
