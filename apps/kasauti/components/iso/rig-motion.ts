import { iso } from "./iso-math"

export type Stage = "Replay" | "Repair" | "Verify"
export type RepairField = "fallback" | "velocity_limit_per_hour"

export function repairField(path?: string): RepairField | null {
  const field = path?.split(".").pop()
  return field === "fallback" || field === "velocity_limit_per_hour"
    ? field
    : null
}

export const padZ = 38
export const padHeight = 4
export const stampZ = 56
export const pressTravel = iso(0, 0, padZ + padHeight).y - iso(0, 0, stampZ).y

export function rigPose(
  from: Stage,
  to: Stage,
  passingField: RepairField | null
) {
  const direct = from === "Replay" && to === "Verify"
  const returning = from === "Verify" && to !== "Verify"
  const press = to === "Verify" && passingField !== null
  return {
    sweep: { Replay: 0.1, Repair: 0.55, Verify: 0.96 }[to],
    deflection: to === "Replay" || !passingField ? 0.95 : 0.12,
    pin: to === "Replay" ? null : passingField,
    press,
    railDuration: direct ? 300 : returning ? 210 : to === "Verify" ? 230 : 240,
    railDelay: returning ? 90 : 0,
    pinDelay: to === "Replay" ? (returning ? 155 : 70) : direct ? 115 : 175,
    pressDelay: press ? (direct ? 300 : 210) : 0,
  }
}
