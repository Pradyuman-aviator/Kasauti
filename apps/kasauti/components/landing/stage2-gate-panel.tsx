"use client"
import { useSelection } from "@/components/iso/use-selection"
import { Button } from "@/dashboard-ui/button"
import { InstrumentPanel } from "./instrument"

export function Stage2GatePanel() {
  const {
    value: { tampered, allAtOnce },
    select,
    instant,
  } = useSelection({ tampered: false, allAtOnce: false })
  const open = !tampered && !allAtOnce
  return (
    <InstrumentPanel
      instant={instant}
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
        onClick={(event) => select({ tampered: !tampered, allAtOnce }, event)}
      >
        Tamper with config
      </Button>
      <Button
        aria-pressed={allAtOnce}
        variant={allAtOnce ? "default" : "outline"}
        onClick={(event) => select({ tampered, allAtOnce: !allAtOnce }, event)}
      >
        Force AllAtOnce
      </Button>
    </InstrumentPanel>
  )
}
