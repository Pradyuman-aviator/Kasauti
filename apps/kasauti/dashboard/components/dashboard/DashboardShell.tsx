import { lazy, Suspense, useState, useSyncExternalStore, type ReactNode } from "react";
import { IconActivity as Activity, IconChartBar as BarChart3, IconCloud as Cloud, IconFingerprint as Fingerprint, IconFlask as FlaskConical, IconLayoutDashboard as LayoutDashboard, IconShieldCheck as ShieldCheck, IconBook as Book, IconLayoutSidebarLeftCollapse, IconLayoutSidebarLeftExpand } from "@tabler/icons-react";
import { ThemeSwitch } from "@/components/landing/interactions";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/dashboard-ui/skeleton";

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
  { id: "overview", href: "/dashboard/", label: "Overview", icon: LayoutDashboard },
  { id: "evidence", href: "/evidence/", label: "Evidence", icon: Activity },
  { id: "benchmarks", href: "/benchmarks/", label: "Benchmarks", icon: BarChart3 },
  { id: "aws-evidence", href: "/aws-evidence/", label: "AWS evidence", icon: Cloud },
  { id: "playground", href: "/playground/", label: "Playground", icon: FlaskConical },
  { id: "docs", href: "/docs/", label: "Docs", icon: Book },
  { id: "verify", href: "/verify/", label: "Attestation verifier", icon: Fingerprint },
];

function DashboardNavigation({ active }: { active: string }) {
  return (
    <nav aria-label="Dashboard" className="dashboard-nav">
      {navigation.map(({ id, href, label, icon: Icon }) => (
        <a key={id} href={href} aria-current={active === id ? "page" : undefined} aria-label={label} title={label}>
          <Icon size={17} aria-hidden="true" />
          <span>{label}</span>
        </a>
      ))}
    </nav>
  );
}

function Brand() {
  return (
    <a className="dashboard-brand" href="/" aria-label="Kasauti home">
      <span><ShieldCheck size={19} aria-hidden="true" /></span>
      <strong>Kasauti</strong>
    </a>
  );
}

export function DashboardShell({ active, children }: { active: string; children: ReactNode }) {
  const mobile = useSyncExternalStore(subscribeToViewport, isMobileViewport);
  const [collapsed, setCollapsed] = useState(false);
  const activeLabel = navigation.find(({ id }) => id === active)?.label ?? "Overview";
  const RailIcon = collapsed ? IconLayoutSidebarLeftExpand : IconLayoutSidebarLeftCollapse;
  return (
    <div className="dashboard-shell" data-collapsed={collapsed || undefined}>
      <a className="dashboard-skip" href="#dashboard-main">Skip to content</a>
      <header className="dashboard-mobile">
        <Brand />
        {mobile && (
          <Suspense fallback={<Skeleton className="size-9 motion-reduce:animate-none" />}>
            <MobileNavigation>
              <DashboardNavigation active={active} />
              <div className="px-6"><ThemeSwitch /></div>
            </MobileNavigation>
          </Suspense>
        )}
      </header>
      <aside id="desktop-dashboard-navigation" className="dashboard-sidebar">
        <Brand />
        <DashboardNavigation active={active} />
      </aside>
      <header className="dashboard-topbar">
        <Button variant="ghost" size="icon" aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed} aria-controls="desktop-dashboard-navigation" onClick={() => setCollapsed(!collapsed)}>
          <RailIcon size={18} aria-hidden="true" />
        </Button>
        <span className="dashboard-crumb">Dashboard <span aria-hidden="true">/</span> <strong>{activeLabel}</strong></span>
        <ThemeSwitch />
      </header>
      <main id="dashboard-main" className="dashboard-main" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}
