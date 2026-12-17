"use client";

import { IconArrowRight, IconBrandGithub, IconMenu2, IconShieldCheck } from "@tabler/icons-react";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/dashboard-ui/sheet";
import { ThemeSwitch } from "./interactions";

export const repository = "https://github.com/Pradyuman-aviator/Kasauti";
const demo = "/playground/?preset=N1";

const links = [
  { id: "dashboard", href: "/dashboard/", label: "Dashboard" },
  { id: "playground", href: "/playground/", label: "Playground" },
  { id: "evidence", href: "/evidence/", label: "Evidence" },
  { id: "benchmarks", href: "/benchmarks/", label: "Benchmarks" },
  { id: "docs", href: "/docs/", label: "Docs" },
] as const;

type Current = (typeof links)[number]["id"] | "home";

function Links({ current, className }: { current: Current; className: string }) {
  return (
    <ul className={className}>
      {links.map(({ id, href, label }) => (
        <li key={id}>
          <a href={href} aria-current={current === id ? "page" : undefined}>{label}</a>
        </li>
      ))}
    </ul>
  );
}

export function PublicNav({ current = "home" }: { current?: Current }) {
  return (
    <header className="public-nav">
      <div className="public-nav-inner">
        <a className="public-brand" href="/" aria-label="Kasauti home">
          <IconShieldCheck size={22} aria-hidden />
          Kasauti
        </a>
        <nav aria-label="Primary" className="public-nav-links">
          <Links current={current} className="public-nav-list" />
        </nav>
        <div className="public-nav-actions">
          <a className="public-nav-icon" href={repository} aria-label="Source on GitHub">
            <IconBrandGithub size={18} aria-hidden />
          </a>
          <ThemeSwitch />
          <a className="public-nav-cta" href={demo}>
            Run the demo <IconArrowRight size={16} aria-hidden />
          </a>
          <Sheet>
            <SheetTrigger className="public-nav-icon public-nav-menu" aria-label="Open navigation">
              <IconMenu2 size={18} aria-hidden />
            </SheetTrigger>
            <SheetContent side="right" className="public-nav-sheet">
              <SheetHeader><SheetTitle>Kasauti</SheetTitle></SheetHeader>
              <nav aria-label="Mobile">
                <Links current={current} className="public-nav-sheet-list" />
              </nav>
              <div className="public-nav-sheet-footer">
                <ThemeSwitch />
                <a className="public-nav-cta" href={demo}>Run the demo <IconArrowRight size={16} aria-hidden /></a>
                <a className="public-nav-sheet-source" href={repository}><IconBrandGithub size={17} aria-hidden /> Source</a>
              </div>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  );
}
