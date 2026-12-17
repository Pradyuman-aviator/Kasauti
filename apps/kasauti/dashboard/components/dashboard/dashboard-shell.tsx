"use client"
import Link from "next/link"
import { useSyncExternalStore, useState, type ReactNode } from "react"
import { usePathname } from "next/navigation"
import {
  Overview,
  Evidence,
  Benchmarks,
  Cloud,
  Book,
  Flask,
  Verifier,
  Collapse,
  Expand,
} from "@/lib/icons"
import { routes } from "@/lib/routes"
import { Brand } from "@/components/shared/navigation"
import { ThemeSwitcher } from "@/components/theme-switcher"
import { Button } from "@/dashboard-ui/button"
import MobileNavigation from "./mobile-navigation"

const groups = [
  {
    name: "Workspace",
    items: [
      { label: "Overview", href: routes.overview, icon: Overview },
      { label: "Evidence", href: routes.evidence, icon: Evidence },
      { label: "Benchmarks", href: routes.benchmarks, icon: Benchmarks },
      { label: "AWS evidence", href: routes.aws, icon: Cloud },
    ],
  },
  {
    name: "Tools",
    items: [
      { label: "Playground", href: routes.playground, icon: Flask },
      { label: "Docs", href: routes.docs, icon: Book },
      { label: "Attestation verifier", href: routes.verifier, icon: Verifier },
    ],
  },
]

function Navigation() {
  const path = usePathname()
  return (
    <nav aria-label="Dashboard" className="dashboard-nav">
      {groups.map((group) => (
        <div key={group.name} className="grid gap-1">
          <p className="px-3 pb-1 text-xs font-medium text-muted-foreground">
            {group.name}
          </p>
          {group.items.map(({ label, href, icon: Icon }) => {
            const content = (
              <>
                <Icon size={18} aria-hidden />
                <span>{label}</span>
              </>
            )
            const current = path.replace(/\/$/, "") === href.replace(/\/$/, "")
            return href.endsWith(".html") ? (
              <a key={href} href={href} title={label} aria-label={label}>
                {content}
              </a>
            ) : (
              <Link
                key={href}
                aria-current={current ? "page" : undefined}
                href={href}
                aria-label={label}
                title={label}
              >
                {content}
              </Link>
            )
          })}
        </div>
      ))}
    </nav>
  )
}

function subscribePreference(listener: () => void) {
  window.addEventListener("storage", listener)
  return () => window.removeEventListener("storage", listener)
}
function readPreference() {
  try {
    return localStorage.getItem("kasauti-sidebar") === "collapsed"
  } catch {
    return false
  }
}

export function DashboardShell({ children }: { children: ReactNode }) {
  const saved = useSyncExternalStore(
    subscribePreference,
    readPreference,
    () => false
  )
  const [preference, setCollapsed] = useState<boolean>()
  const collapsed = preference ?? saved
  function toggle() {
    setCollapsed(!collapsed)
    try {
      localStorage.setItem(
        "kasauti-sidebar",
        collapsed ? "expanded" : "collapsed"
      )
    } catch {
      /* Keep the in-memory preference. */
    }
  }
  const Toggle = collapsed ? Expand : Collapse
  return (
    <div className="dashboard-shell" data-collapsed={collapsed || undefined}>
      <a href="#dashboard-main" className="dashboard-skip">
        Skip to content
      </a>
      <header className="dashboard-mobile">
        <Brand />
        <MobileNavigation>
          <Navigation />
          <div className="px-4">
            <ThemeSwitcher />
          </div>
        </MobileNavigation>
      </header>
      <aside id="desktop-dashboard-navigation" className="dashboard-sidebar">
        <div className="sidebar-brand">
          <Brand />
        </div>
        <Navigation />
      </aside>
      <header className="dashboard-topbar">
        <Button
          variant="ghost"
          size="icon"
          onClick={toggle}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
          aria-controls="desktop-dashboard-navigation"
        >
          <Toggle aria-hidden />
        </Button>
        <div className="ml-auto">
          <ThemeSwitcher />
        </div>
      </header>
      <main id="dashboard-main" tabIndex={-1} className="dashboard-main">
        {children}
      </main>
    </div>
  )
}
