export type GateKey = "N1" | "N2" | "S6";

export interface VerifyReason {
  kind: "contract" | "behaviour";
  id?: string;
  field?: string;
  from?: string;
  to?: string;
  requests?: number;
  count?: number;
  of: number;
  examples?: string[];
  effect: string;
  why?: string;
}

export interface VerifyReport {
  run_id: string;
  stage: string;
  verdict: string;
  reasons: VerifyReason[];
  notes: string[];
  versions: {
    candidate: number;
    baseline: number;
  };
  corpus_size?: number;
}

export interface RepairOption {
  option: number;
  title?: string;
  summary?: string;
  revert?: string[];
  kept?: number;
  of?: number;
  patch_units?: number;
  verdict?: string;
}

export interface PaymentScenarioRecord {
  verify: VerifyReport;
  repair?: {
    options?: RepairOption[];
  };
}

export interface S6Side {
  verdict: string;
  effect: number;
  inventory_size: number;
  authorized_abs: number;
  message: string;
  target_set: string[];
  target_set_sha256: string;
  inventory_digest: string;
}

export interface S6Record {
  ok: S6Side;
  bad: S6Side;
}

export interface DashboardFixtures {
  N1: PaymentScenarioRecord;
  N2: PaymentScenarioRecord;
  S6: S6Record;
}
