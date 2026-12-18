import { useState } from "react"

// Keyboard and assistive-technology clicks have zero detail. Commit those poses
// immediately, including when the same control interrupts a pointer transition.
export function useSelection<T>(initial: T) {
  const [state, setState] = useState({
    previous: initial,
    value: initial,
    instant: false,
  })
  function select(value: T, event: { detail: number }) {
    const instant = event.detail === 0
    setState((current) =>
      current.value === value && !instant
        ? current
        : { previous: current.value, value, instant }
    )
  }
  return { ...state, select }
}
