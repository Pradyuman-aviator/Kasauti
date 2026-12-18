"use client"
import { useSelection } from "@/components/iso/use-selection"
import { Button } from "@/dashboard-ui/button"
import { repairField } from "@/components/iso/rig-motion"
import n1 from "@/public/data/n1.json"
import { InstrumentPanel } from "./instrument"

export function ReplayDiffPanel() {
  const { value: selected, select, instant } = useSelection<number | null>(null)
  const option = selected === null ? null : n1.repair.options[selected]
  return (
    <InstrumentPanel
      instant={instant}
      kind="repair"
      selected={repairField(option?.revert[0])}
      status={
        <>
          {option
            ? `${option.kept} / ${option.of} kept · ${option.verdict.replaceAll("_", " ")}`
            : `Candidate · ${n1.verify.verdict}`}
        </>
      }
    >
      {n1.repair.options.map(({ option, revert }, i) => (
        <Button
          key={option}
          variant={selected === i ? "default" : "outline"}
          aria-pressed={selected === i}
          onClick={(event) => select(i, event)}
        >
          Revert{" "}
          {revert[0].endsWith(".fallback") ? "fallback" : "velocity limit"}
        </Button>
      ))}
      <Button
        variant="ghost"
        disabled={!option}
        onClick={(event) => select(null, event)}
      >
        Reset
      </Button>
    </InstrumentPanel>
  )
}
