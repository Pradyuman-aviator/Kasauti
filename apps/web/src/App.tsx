import { lazy, Suspense } from "react";
import { DashboardShell } from "@/components/dashboard/DashboardShell";
import { LoadingPanel } from "@/components/dashboard/LoadState";
import Overview from "@/pages/Overview";

const pages = {
  evidence: lazy(() => import("@/pages/Evidence")),
  benchmarks: lazy(() => import("@/pages/Benchmarks")),
  "aws-evidence": lazy(() => import("@/pages/AwsEvidence")),
  overview: Overview,
};

export default function App({ page }: { page?: string }) {
  const active = page === "evidence" || page === "benchmarks" || page === "aws-evidence" ? page : "overview";
  const Page = pages[active];
  return (
    <DashboardShell active={active}>
      <Suspense fallback={<LoadingPanel message="Loading page" />}>
        <Page />
      </Suspense>
    </DashboardShell>
  );
}
