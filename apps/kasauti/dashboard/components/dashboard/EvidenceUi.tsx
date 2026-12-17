import type { ReactNode } from "react";
import { ArrowUpRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";

export function VerdictBadge({ verdict }: { verdict: string }) {
  const color = verdict === "BLOCKED" ? "red" : verdict === "PASS" ? "green" : verdict.startsWith("REVIEW") ? "amber" : "gray";
  return <Badge variant="dot" color={color}>{verdict}</Badge>;
}

export function EvidenceBadges({ simulated }: { simulated: boolean }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Badge variant="dot" color="gray">MEASURED</Badge>
      {simulated && <Badge variant="dot" color="accent">SIMULATED</Badge>}
    </div>
  );
}

export function SourceLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a className="source-link" href={href} target="_blank" rel="noreferrer">
      {children} <ArrowUpRight size={15} aria-hidden="true" />
    </a>
  );
}
