"use client"
import dynamic from "next/dynamic"
import { useEffect, useRef, useState } from "react"
import { gates, totals } from "@/lib/benchmark-data"

const Chart = dynamic(
  () =>
    import("@/dashboard/components/dashboard/benchmark-chart").then(
      (m) => m.BenchmarkChart
    ),
  { ssr: false }
)

export function Results() {
  const host = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true)
          observer.disconnect()
        }
      },
      { rootMargin: "400px" }
    )
    observer.observe(host.current!)
    return () => observer.disconnect()
  }, [])
  return (
    <div ref={host} className="min-h-90">
      {visible && <Chart data={gates} />}
      <ul className="sr-only">
        {gates.map((g) => (
          <li key={g.name}>
            {g.name} blocked {g.harmful} of {totals.harmful} harmful and{" "}
            {g.harmless} of {totals.harmless}
            harmless changes.
          </li>
        ))}
      </ul>
    </div>
  )
}
