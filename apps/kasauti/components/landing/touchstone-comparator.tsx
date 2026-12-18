"use client";

export type SimulationMode = "candidate" | "repaired" | "tamper";

// Deterministic sample of 24 replayed requests; indices in DIVERGENT_INDICES flip DECLINE -> APPROVE on v43
const DIVERGENT_INDICES = new Set([2, 7, 11, 16, 21]);

interface TouchstoneComparatorProps {
  mode: SimulationMode;
}

export function TouchstoneComparator({ mode }: TouchstoneComparatorProps) {
  const hasDrift = mode === "candidate";

  return (
    <div className="space-y-3 rounded-xl border border-border/60 bg-background p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold tracking-tight text-foreground">
            Stage 1 · Behavioral Replay Matrix
          </span>
          <span className="rounded border border-border/60 px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground tabular-nums">
            JSON Schema: HTTP 200
          </span>
        </div>
        <span className="font-mono text-xs font-semibold text-foreground tabular-nums">
          {hasDrift ? "37 / 2,000 DECLINE → APPROVE" : "0 / 2,000 divergent · PASS"}
        </span>
      </div>

      {/* Parallel lanes: v42 Baseline vs v43 Candidate */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {/* Baseline v42 */}
        <div className="space-y-2 rounded-lg border border-border/60 bg-card/50 p-3">
          <div className="flex items-center justify-between text-xs">
            <span className="font-mono font-medium text-foreground">v42 · Baseline</span>
            <span className="font-mono text-[11px] text-muted-foreground tabular-nums">new_device: DECLINE</span>
          </div>
          <div className="grid grid-cols-12 gap-1" aria-label="Baseline request outcomes">
            {Array.from({ length: 24 }, (_, idx) => (
              <span
                key={idx}
                className="h-3.5 rounded-[3px] border border-border/60 bg-muted/40"
                title={`Request #${idx + 1}: DECLINE`}
              />
            ))}
          </div>
        </div>

        {/* Candidate / Repaired v43 */}
        <div className="space-y-2 rounded-lg border border-border/60 bg-card/50 p-3">
          <div className="flex items-center justify-between text-xs">
            <span className="font-mono font-medium text-foreground">
              {hasDrift ? "v43 · Candidate (154 edits)" : "v43 · Repaired (153 / 154 kept)"}
            </span>
            <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
              {hasDrift ? "fallback: inherit" : "fallback: reverted"}
            </span>
          </div>
          <div className="grid grid-cols-12 gap-1" aria-label="Candidate request outcomes">
            {Array.from({ length: 24 }, (_, idx) => {
              const flipped = hasDrift && DIVERGENT_INDICES.has(idx);
              return (
                <span
                  key={idx}
                  className={`h-3.5 rounded-[3px] border transition-all duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] ${
                    flipped
                      ? "scale-105 border-foreground bg-foreground"
                      : "border-border/60 bg-muted/40"
                  }`}
                  title={flipped ? `Request #${idx + 1}: APPROVE (silent violation)` : `Request #${idx + 1}: DECLINE`}
                />
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
