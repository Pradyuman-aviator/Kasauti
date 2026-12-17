"use client"
import { useState } from "react"
import { Button } from "@/dashboard-ui/button"
import { InstrumentPanel } from "./instrument"

export function Stage2GatePanel() {
  const [tampered, setTampered] = useState(false)
  const [allAtOnce, setAllAtOnce] = useState(false)
  const open = !tampered && !allAtOnce
  return (
    <InstrumentPanel
      kind="gate"
      active={open}
      status={
        <>
          {tampered
            ? "Refused · Hash mismatch"
            : allAtOnce
              ? "Refused · Rollout policy"
              : "Allowed · Signed repair"}
        </>
      }
    >
      <Button
        aria-pressed={tampered}
        variant={tampered ? "default" : "outline"}
        onClick={() => setTampered(!tampered)}
      >
        Tamper with config
      </Button>
      <Button
        aria-pressed={allAtOnce}
        variant={allAtOnce ? "default" : "outline"}
        onClick={() => setAllAtOnce(!allAtOnce)}
      >
        Force AllAtOnce
      </Button>
    </InstrumentPanel>
  )
}
