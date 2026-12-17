import type { GateKey } from "@/types";

export const GATE_META: Record<
  GateKey,
  { label: string; title: string; jsonPath: string; simulated: boolean }
> = {
  N1: {
    label: "N1",
    title: "Payment Policy — Risky Approvals",
    jsonPath: "/data/n1.json",
    simulated: true,
  },
  N2: {
    label: "N2",
    title: "Payment Policy — Secondary Gate",
    jsonPath: "/data/n2.json",
    simulated: true,
  },
  S6: {
    label: "S6",
    title: "Empty Selector vs Passing Control",
    jsonPath: "/data/s6.json",
    simulated: false,
  },
};
