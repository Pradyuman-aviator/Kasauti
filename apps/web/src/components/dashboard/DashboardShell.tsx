import { lazy, Suspense, useSyncExternalStore, type ReactNode } from "react";
import { Activity, BarChart3, Cloud, Fingerprint, FlaskConical, LayoutDashboard, ShieldCheck } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

const MobileNavigation = lazy(() => import("./MobileNavigation"));
const mobileViewport = window.matchMedia("(width < 48rem)");

function subscribeToViewport(notify: () => void) {
  mobileViewport.addEventListener("change", notify);
  return () => mobileViewport.removeEventListener("change", notify);
}

function isMobileViewport() {
  return mobileViewport.matches;
}

const navigation = [
  { id: "overview", href: "/", label: "Overview", icon: LayoutDashboard },
  { id: "evidence", href: "/evidence/", label: "Evidence", icon: Activity },
  { id: "benchmarks", href: "/benchmarks/", label: "Benchmarks", icon: BarChart3 },
  { id: "aws-evidence", href: "/aws-evidence/", label: "AWS evidence", icon: Cloud },
  { id: "playground", href: "/playground/", label: "Playground", icon: FlaskConical },
  { id: "verify", href: "/verify/", label: "Attestation verifier", icon: Fingerprint },
];

function DashboardNavigation({ active }: { active: string }) {
  return (
    <nav aria-label="Dashboard" className="dashboard-nav">
      {navigation.map(({ id, href, label, icon: Icon }) => (
        <a key={id} href={href} aria-current={active === id ? "page" : undefined}>
          <Icon size={17} aria-hidden="true" />
          {label}
        </a>
      ))}
    </nav>
  );
}

function Brand() {
  return (
    <a className="dashboard-brand" href="/">
      <span><ShieldCheck size={19} aria-hidden="true" /></span>
      Kasauti
    </a>
  );
}

export function DashboardShell({ active, children }: { active: string; children: ReactNode }) {
  const mobile = useSyncExternalStore(subscribeToViewport, isMobileViewport);
  return (
    <div className="dashboard-shell">
      <a className="dashboard-skip" href="#dashboard-main">Skip to content</a>
      <header className="dashboard-mobile">
        <Brand />
        {mobile && (
          <Suspense fallback={<Skeleton className="size-9 motion-reduce:animate-none" />}>
            <MobileNavigation><DashboardNavigation active={active} /></MobileNavigation>
          </Suspense>
        )}
      </header>
      <aside className="dashboard-sidebar">
        <Brand />
        <DashboardNavigation active={active} />
      </aside>
      <main id="dashboard-main" className="dashboard-main" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}
