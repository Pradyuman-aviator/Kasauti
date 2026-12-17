import type { GateKey } from "@/types";

export const GATE_META: Record<
  GateKey,
  { label: string; title: string; jsonPath: string; simulated: boolean }
> = {
  N1: {
    label: "N1",
    title: "Risky payment approvals",
    jsonPath: "/data/n1.json",
    simulated: true,
  },
  N2: {
    label: "N2",
    title: "Pricing unit slip",
    jsonPath: "/data/n2.json",
    simulated: true,
  },
  S6: {
    label: "S6",
    title: "Empty cleanup selector",
    jsonPath: "/data/s6.json",
    simulated: true,
  },
};

export const gates = ["N1", "N2", "S6"] as const;
