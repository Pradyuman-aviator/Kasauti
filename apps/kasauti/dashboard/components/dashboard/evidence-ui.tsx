import type { ReactNode } from "react"
import { ArrowUpRight, Pass, Blocked, Warning, Evidence } from "@/lib/icons"

export function VerdictBadge({ verdict }: { verdict: string }) {
  const label = verdict.toUpperCase()
  const tone = ["PASS", "DEPLOYED"].includes(label)
    ? "pass"
    : ["BLOCKED", "REFUSED"].includes(label)
      ? "blocked"
      : label === "REVIEW_REQUIRED"
        ? "review"
        : "neutral"
  const Icon = {
    pass: Pass,
    blocked: Blocked,
    review: Warning,
    neutral: Evidence,
  }[tone]
  return (
    <span
      data-verdict={tone}
      className="inline-flex w-fit items-center gap-1 rounded-md px-2 py-1 text-xs font-medium whitespace-nowrap"
      style={{
        color: tone === "neutral" ? "var(--ks-ink)" : `var(--ks-${tone})`,
        background:
          tone === "neutral" ? "var(--ks-tint)" : `var(--ks-${tone}-bg)`,
      }}
    >
      <Icon size={14} aria-hidden />
      {label[0] + label.slice(1).replaceAll("_", " ").toLowerCase()}
    </span>
  )
}

export function EvidenceBadges({ simulated }: { simulated: boolean }) {
  return (
    <span className="text-xs text-muted-foreground">
      Measured{simulated && " · Simulated inputs"}
    </span>
  )
}

export function SourceLink({
  href,
  children,
}: {
  href: string
  children: ReactNode
}) {
  return (
    <a className="source-link" href={href} target="_blank" rel="noreferrer">
      {children}
      <ArrowUpRight size={15} aria-hidden />
    </a>
  )
}
