import type { DashboardFixtures } from "@/types";
import { GATE_META } from "./scenarios";

async function readFixture<T>(path: string): Promise<T> {
  const response = await fetch(path, { cache: "no-cache" });
  if (!response.ok) throw new Error(`Could not load ${path} (HTTP ${response.status}).`);
  return response.json() as Promise<T>;
}

export async function loadEvidence() {
  try {
    const [N1, N2, S6] = await Promise.all([
      readFixture<DashboardFixtures["N1"]>(GATE_META.N1.jsonPath),
      readFixture<DashboardFixtures["N2"]>(GATE_META.N2.jsonPath),
      readFixture<DashboardFixtures["S6"]>(GATE_META.S6.jsonPath),
    ]);
    return { status: "ready", fixtures: { N1, N2, S6 } } as const;
  } catch (error) {
    return { status: "error", message: error instanceof Error ? error.message : "Unable to load records." } as const;
  }
}
