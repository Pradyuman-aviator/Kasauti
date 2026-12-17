"use client"
import { useState } from "react"
import { Button } from "@/dashboard-ui/button"
import n1 from "@/public/data/n1.json"
import { InstrumentPanel } from "./instrument"

const changes = n1.verify.reasons
  .filter((r) => r.field === "$.decision")
  .reverse()
export function RequestTraceTable() {
  const [index, setIndex] = useState(0)
  const change = changes[index]
  return (
    <InstrumentPanel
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
          onClick={() => setIndex(i)}
        >
          {item.from} → {item.to}
        </Button>
      ))}
    </InstrumentPanel>
  )
}
