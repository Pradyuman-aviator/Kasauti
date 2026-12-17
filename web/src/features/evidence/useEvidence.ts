import { useEffect, useState } from "react";
import type { DashboardFixtures } from "@/types";
import { GATE_META } from "./gates";

type EvidenceState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; fixtures: DashboardFixtures };

async function readFixture<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal, cache: "no-cache" });
  if (!response.ok) throw new Error(`Could not load ${path} (HTTP ${response.status}).`);
  return response.json() as Promise<T>;
}

export function useEvidence() {
  const [state, setState] = useState<EvidenceState>({ status: "loading" });
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;

    Promise.all([
      readFixture<DashboardFixtures["N1"]>(GATE_META.N1.jsonPath, signal),
      readFixture<DashboardFixtures["N2"]>(GATE_META.N2.jsonPath, signal),
      readFixture<DashboardFixtures["S6"]>(GATE_META.S6.jsonPath, signal),
    ]).then(([N1, N2, S6]) => {
      if (!signal.aborted) setState({ status: "ready", fixtures: { N1, N2, S6 } });
    }).catch((error: unknown) => {
      if (!signal.aborted) {
        setState({
          status: "error",
          message: error instanceof Error ? error.message : "Unable to load evidence.",
        });
      }
    });

    return () => controller.abort();
  }, [revision]);

  function refresh() {
    setState({ status: "loading" });
    setRevision((value) => value + 1);
  }

  return { state, refresh };
}
