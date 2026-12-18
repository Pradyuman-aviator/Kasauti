"use client"
import { useSelection } from "@/components/iso/use-selection"
import { Button } from "@/dashboard-ui/button"
import n1 from "@/public/data/n1.json"
import { InstrumentPanel } from "./instrument"

const changes = n1.verify.reasons
  .filter((r) => r.field === "$.decision")
  .reverse()
export function RequestTraceTable() {
  const { value: index, select, instant } = useSelection(0)
  const change = changes[index]
  return (
    <InstrumentPanel
      instant={instant}
      kind="compare"
      active={change.effect === "BLOCKED"}
      status={
        <>
          {change.count} / {change.of.toLocaleString("en-US")} requests ·{" "}
          {change.effect.replaceAll("_", " ")}
        </>
      }
    >
      {changes.map((item, i) => (
        <Button
          key={item.from}
          aria-pressed={index === i}
          variant={index === i ? "default" : "outline"}
          onClick={(event) => select(i, event)}
        >
          {item.from} → {item.to}
        </Button>
      ))}
    </InstrumentPanel>
  )
}
