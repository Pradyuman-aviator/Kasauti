"use client";

import { ArrowRight, Pass as Check, Lock, ShieldCheck, XIcon as X } from "@/lib/icons";
import type { SimulationMode } from "./touchstone-comparator";

interface GateLockBarProps {
  mode: SimulationMode;
}

export function GateLockBar({ mode }: GateLockBarProps) {
  const pins = [
    {
      label: "Config SHA-256",
      detail: mode === "candidate" ? "Not signed (BLOCKED)" : mode === "tamper" ? "Hash mismatch" : "sha256:9f4a…c12e",
      ok: mode === "repaired",
    },
    {
      label: "KMS DSSE Sig",
      detail: mode === "candidate" ? "Skipped" : mode === "tamper" ? "Untrusted / missing" : "ECDSA P-256 valid",
      ok: mode === "repaired",
    },
    {
      label: "Broker Intent",
      detail: mode === "tamper" ? "AllAtOnce refused" : mode === "candidate" ? "No intent" : "Linear10Pct · locked",
      ok: mode === "repaired",
    },
  ];

  const gateStatus =
    mode === "repaired"
      ? { label: "COMPLETE", sub: "Stage 2 accepted", passed: true }
      : mode === "tamper"
        ? { label: "REFUSED", sub: "Fail closed · AccessDenied", passed: false }
        : { label: "HALTED", sub: "Blocked at Stage 1", passed: false };

  return (
    <div className="space-y-3 rounded-xl border border-border/60 bg-background p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold tracking-tight text-foreground">
          Stage 2 · Cryptographic 3-Pin Gate Lock
        </span>
        <span className="font-mono text-[11px] text-muted-foreground">
          AppConfig PRE_START_DEPLOYMENT
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-[1fr_auto_220px] lg:items-center">
        {/* 3 cryptographic pins */}
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {pins.map((pin) => (
            <div
              key={pin.label}
              className={`flex items-start justify-between gap-2 rounded-lg border p-3 transition-colors duration-200 ${
                pin.ok
                  ? "border-border/80 bg-card text-foreground"
                  : "border-border/50 bg-muted/20 text-muted-foreground"
              }`}
            >
              <div className="space-y-0.5">
                <div className="text-xs font-medium">{pin.label}</div>
                <div className="font-mono text-[11px] tabular-nums opacity-80">{pin.detail}</div>
              </div>
              <span
                className={`mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border ${
                  pin.ok
                    ? "border-foreground bg-foreground text-background"
                    : "border-border/60 text-muted-foreground"
                }`}
              >
                {pin.ok ? <Check size={11} aria-hidden="true" /> : <X size={11} aria-hidden="true" />}
              </span>
            </div>
          ))}
        </div>

        <div className="hidden text-muted-foreground/50 lg:flex" aria-hidden="true">
          <ArrowRight size={16} />
        </div>

        {/* Stage 2 Gate outcome */}
        <div
          className={`flex items-center justify-between gap-3 rounded-lg border p-3.5 transition-colors duration-200 ${
            gateStatus.passed
              ? "border-foreground bg-foreground text-background"
              : "border-border/60 bg-card text-foreground"
          }`}
        >
          <div className="space-y-0.5">
            <div className="font-mono text-xs font-semibold tabular-nums">{gateStatus.label}</div>
            <div
              className={`text-[11px] ${
                gateStatus.passed ? "text-background/80" : "text-muted-foreground"
              }`}
            >
              {gateStatus.sub}
            </div>
          </div>
          {gateStatus.passed ? (
            <ShieldCheck size={18} aria-hidden="true" />
          ) : (
            <Lock size={18} aria-hidden="true" />
          )}
        </div>
      </div>
    </div>
  );
}
