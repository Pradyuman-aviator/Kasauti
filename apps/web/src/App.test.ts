import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import type { PaymentScenarioRecord, S6Record } from "./types";

function loadJson<T>(name: string): T {
  const filePath = resolve(__dirname, "../public/data", name);
  return JSON.parse(readFileSync(filePath, "utf-8")) as T;
}

describe("Kasauti dashboard fixtures", () => {
  it("loads N1 with BLOCKED verdict and measured reasons", () => {
    const n1 = loadJson<PaymentScenarioRecord>("n1.json");
    expect(n1.verify.verdict).toBe("BLOCKED");
    expect(n1.verify.reasons.length).toBeGreaterThan(0);
    expect(n1.verify.versions.baseline).toBe(42);
    expect(n1.verify.versions.candidate).toBe(43);
  });

  it("loads N2 with valid verify structure", () => {
    const n2 = loadJson<PaymentScenarioRecord>("n2.json");
    expect(n2.verify.run_id).toBeTruthy();
    expect(Array.isArray(n2.verify.reasons)).toBe(true);
  });

  it("loads S6 with ok PASS and bad BLOCKED against full inventory", () => {
    const s6 = loadJson<S6Record>("s6.json");
    expect(s6.ok.verdict).toBe("PASS");
    expect(s6.bad.verdict).toBe("BLOCKED");
    expect(s6.ok.inventory_size).toBe(s6.bad.inventory_size);
    expect(s6.bad.effect).toBeGreaterThan(s6.bad.authorized_abs);
  });
});
