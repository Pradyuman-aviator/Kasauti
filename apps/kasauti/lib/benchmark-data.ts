export const gates = [
  { name: "Kasauti", harmful: 42, harmless: 8 },
  { name: "JSON Schema", harmful: 10, harmless: 20 },
  { name: "Spec-only unit tests", harmful: 20, harmless: 20 },
  { name: "Historical invariants", harmful: 42, harmless: 28 },
  { name: "Crash-only replay", harmful: 10, harmless: 0 },
]

export const totals = { harmful: 42, harmless: 98 }
export function rate(count: number, total: number) {
  return (count / total) * 100
}
export function percent(count: number, total: number) {
  return rate(count, total).toFixed(1) + "%"
}
