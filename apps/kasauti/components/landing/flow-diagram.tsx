"use client"

import type { CSSProperties } from "react"
import { useSelection } from "@/components/iso/use-selection"
import {
  repairFields,
  repairLabel,
  rigPose,
  type Stage,
} from "@/components/iso/rig-motion"
import { Button } from "@/dashboard-ui/button"
import { RigBase } from "@/components/iso/rig-base"
import { RigReplayCarriage } from "@/components/iso/rig-replay-carriage"
import { RigRepairGate } from "@/components/iso/rig-repair-gate"
import { RigVerifySeal } from "@/components/iso/rig-verify-seal"
import n1 from "@/public/data/n1.json"

const stages = ["Replay", "Repair", "Verify"] as const
const repair = n1.repair.options.find(
  (option) =>
    option.verdict === "PASS" &&
    repairFields(option.revert).length === option.revert.length
)
const passingFields = repairFields(repair?.revert)
const impact = n1.verify.reasons.find((r) => r.id === "no-new-risky-approvals")
const summary = {
  Replay: `${impact?.requests} risky approvals · ${n1.verify.verdict}`,
  Repair: repair
    ? `Revert ${repairLabel(repair.revert)} · ${repair.kept} of ${repair.of} edits kept`
    : "No passing repair",
  Verify: repair ? `Re-verification · ${repair.verdict}` : "No passing recheck",
}

function VerificationRig({
  stage,
  previous,
  instant,
}: {
  stage: Stage
  previous: Stage
  instant: boolean
}) {
  const pose = rigPose(previous, stage, passingFields)
  const timing = {
    "--rail-duration": `${pose.railDuration}ms`,
    "--rail-delay": `${pose.railDelay}ms`,
    "--needle-duration": "160ms",
    "--needle-delay": `${pose.railDelay + 60}ms`,
    "--press-delay": `${pose.pressDelay}ms`,
    "--pin-delay": `${pose.pinDelay}ms`,
    "--pin-duration": "135ms",
  } as CSSProperties
  return (
    <svg
      data-instrument=""
      data-instant={instant || undefined}
      style={timing}
      viewBox="225 65 540 360"
      className="mx-auto w-full max-w-[36rem]"
      aria-hidden
    >
      <RigBase />
      <RigReplayCarriage
        active={stage === "Replay"}
        sweep={pose.sweep}
        deflection={pose.deflection}
      />
      <RigRepairGate selected={pose.pins} />
      <RigVerifySeal pressed={pose.press} />
    </svg>
  )
}

export function FlowDiagram() {
  const {
    value: stage,
    previous,
    instant,
    select,
  } = useSelection<Stage>("Replay")
  return (
    <figure
      aria-label="Recorded N1 payment replay"
      className="mx-auto w-full max-w-xl"
    >
      <VerificationRig stage={stage} previous={previous} instant={instant} />
      <figcaption className="flex flex-col items-center gap-4">
        <div
          role="group"
          aria-label="Verification stage"
          className="flex items-center gap-1"
        >
          {stages.map((label) => (
            <Button
              key={label}
              variant={stage === label ? "default" : "ghost"}
              aria-pressed={stage === label}
              onClick={(event) => select(label, event)}
            >
              {label}
            </Button>
          ))}
        </div>
        <span
          aria-live="polite"
          className="inline-flex min-h-8 items-center justify-center gap-2 text-center font-mono text-xs tabular-nums"
        >
          <span
            className="size-2 rounded-full"
            style={{
              background:
                stage === "Replay" || !repair
                  ? "var(--ks-blocked)"
                  : stage === "Repair"
                    ? "var(--ks-accent)"
                    : "var(--ks-pass)",
            }}
          />
          {summary[stage]}
        </span>
      </figcaption>
    </figure>
  )
}
