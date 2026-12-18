import {
  rigPose,
  pressTravel,
  stampZ,
  padHeight,
  padZ,
  repairField,
} from "../components/iso/rig-motion"
import n1 from "../public/data/n1.json"

import { test, expect } from "bun:test"
import { verifyEnvelope, bytesToHex } from "../dashboard/features/verify/crypto"
import { changes } from "../dashboard/features/playground/api"
const sample = (name) =>
  Bun.file(new URL("../public/verify/sample/" + name, import.meta.url)).text()
const key = await sample("public_key.pem")
const envelope = await sample("envelope.json")

test("original fixture authenticates and hashes the exact configuration", async () => {
  const checked = await verifyEnvelope(envelope, key)
  expect(checked.match).toBeTruthy()
  expect(checked.expected).toBe(true)
  const text = await sample("content.json")
  const digest = async (raw) =>
    bytesToHex(
      new Uint8Array(
        await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw))
      )
    )
  expect(await digest(text)).toBe(checked.sha)
  expect(await digest(text + " ")).not.toBe(checked.sha)
})
test("tampered payload fails, malformed envelope and missing signatures are rejected", async () => {
  const changed = await sample("tampered_envelope.json")
  expect((await verifyEnvelope(changed, key)).match).toBeNull()
  await expect(verifyEnvelope("{}", key)).rejects.toThrow()
  await expect(verifyEnvelope(envelope, "bad key")).rejects.toThrow()
  await expect(
    verifyEnvelope(
      JSON.stringify({ ...JSON.parse(envelope), signatures: [] }),
      key
    )
  ).rejects.toThrow()
})
test("compare nested fields, including zero, additions, and removals", () => {
  expect(changes({ a: { b: 1 }, c: true }, { a: { b: 0 }, d: null })).toEqual([
    "a.b\n- 1\n+ 0",
    "c\n- true\n+ (removed)",
    "d\n- (absent)\n+ null",
  ])
})

test("Only the recorded passing repair reaches the verification pad", () => {
  const fields = n1.repair.options.map((option) =>
    repairField(option.revert[0])
  )
  expect(new Set(fields)).toEqual(
    new Set(["fallback", "velocity_limit_per_hour"])
  )
  const passing = n1.repair.options.find((option) => option.verdict === "PASS")
  const field = repairField(passing.revert[0])
  expect(field).toBe("fallback")
  expect(stampZ - pressTravel).toBe(padZ + padHeight)
  for (const from of ["Replay", "Repair", "Verify"]) {
    for (const to of ["Replay", "Repair", "Verify"]) {
      const pose = rigPose(from, to, field)
      expect(pose.pin).toBe(to === "Replay" ? null : field)
      expect(pose.press).toBe(to === "Verify")
      expect(rigPose(from, to, null).press).toBe(false)
      if (from === "Verify" && from !== to) expect(pose.railDelay).toBe(90)
    }
  }
})
