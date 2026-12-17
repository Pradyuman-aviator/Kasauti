"use client"

import { useState } from "react"
import { Button } from "@/dashboard-ui/button"
import { RigBase } from "@/components/iso/rig-base"
import { RigReplayCarriage } from "@/components/iso/rig-replay-carriage"
import { RigRepairGate } from "@/components/iso/rig-repair-gate"
import { RigVerifySeal } from "@/components/iso/rig-verify-seal"
import n1 from "@/public/data/n1.json"

const stages = ["Replay", "Repair", "Verify"]
const repair = n1.repair.options[0]
const impact = n1.verify.reasons.find((r) => r.id === "no-new-risky-approvals")
const summary = [
  `${impact?.requests} risky approvals · ${n1.verify.verdict}`,
  `${repair.kept} of ${repair.of} edits kept`,
  `Re-verification · ${repair.verdict}`,
]

export function VerificationRig({ stage }: { stage: number }) {
  return (
    <svg
      data-instrument=""
      viewBox="225 65 540 360"
      className="mx-auto w-full max-w-[36rem]"
      aria-hidden
    >
      <RigBase />
      <RigReplayCarriage
        active={stage === 0}
        sweep={[0.1, 0.55, 0.96][stage]}
        deflection={stage === 0 ? 0.95 : 0.12}
      />
      <RigRepairGate active={stage === 1} lift={stage === 0 ? 0 : 1} />
      <RigVerifySeal active={stage === 2} press={stage === 2 ? 1 : 0} />
    </svg>
  )
}

export function FlowDiagram() {
  const [stage, setStage] = useState(0)
  return (
    <figure
      aria-label="Recorded N1 payment replay"
      className="mx-auto w-full max-w-xl"
    >
      <VerificationRig stage={stage} />
      <figcaption className="flex flex-col items-center gap-4">
        <div
          role="group"
          aria-label="Verification stage"
          className="flex items-center gap-1"
        >
          {stages.map((label, i) => (
            <Button
              key={label}
              variant={stage === i ? "default" : "ghost"}
              aria-pressed={stage === i}
              onClick={() => setStage(i)}
            >
              {label}
            </Button>
          ))}
        </div>
        <span
          aria-live="polite"
          className="inline-flex items-center gap-2 font-mono text-xs tabular-nums"
        >
          <span
            className="size-2 rounded-full"
            style={{
              background: [
                "var(--ks-blocked)",
                "var(--ks-accent)",
                "var(--ks-pass)",
              ][stage],
            }}
          />
          {summary[stage]}
        </span>
      </figcaption>
    </figure>
  )
}
