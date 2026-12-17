"use client"
import { useState } from "react"
import { Button } from "@/dashboard-ui/button"
import n1 from "@/public/data/n1.json"
import { InstrumentPanel } from "./instrument"

export function ReplayDiffPanel() {
  const [selected, setSelected] = useState<number | null>(null)
  const option = selected === null ? null : n1.repair.options[selected]
  return (
    <InstrumentPanel
      kind="repair"
      active={!!option}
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
          onClick={() => setSelected(i)}
        >
          Revert{" "}
          {revert.length > 1 ? "both edits" : revert[0].endsWith(".fallback") ? "fallback" : "velocity limit"}
        </Button>
      ))}
      <Button
        variant="ghost"
        disabled={!option}
        onClick={() => setSelected(null)}
      >
        Reset
      </Button>
    </InstrumentPanel>
  )
}
