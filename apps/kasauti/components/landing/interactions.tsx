"use client"

import { useState } from "react"
import Link from "next/link"
import { Github } from "@/lib/icons"
import { Menu } from "@/lib/icons"
import { Button } from "@/dashboard-ui/button"
import {
  Sheet,
  SheetTrigger,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/dashboard-ui/sheet"
import { ThemeSwitcher as ThemeSwitch } from "@/components/theme-switcher"
import { Brand, Action } from "@/components/shared/navigation"
import { routes } from "@/lib/routes"
import { repository } from "./content"

export { ThemeSwitch }
const links = [
  ["How it works", "/#workflow"],
  ["Benchmarks", "/#benchmarks"],
  ["Docs", routes.docs],
]

function Navigation({ close }: { close?: () => void }) {
  return (
    <nav
      aria-label={close ? "Mobile" : "Primary"}
      className={
        close ? "flex flex-col gap-2 px-5" : "hidden items-center gap-6 lg:flex"
      }
    >
      {links.map(([name, href]) => (
        <Link
          key={href}
          href={href}
          onClick={close}
          className="py-2 text-sm font-medium text-muted-foreground hover:text-foreground"
        >
          {name}
        </Link>
      ))}
      <a
        href={repository}
        aria-label="GitHub"
        onClick={close}
        className="inline-flex items-center gap-2 py-2 text-sm text-muted-foreground hover:text-foreground"
      >
        <Github size={17} aria-hidden />
        {close && "GitHub"}
      </a>
    </nav>
  )
}

export function SiteHeader() {
  const [open, setOpen] = useState(false)
  return (
    <header className="home-header sticky top-0 z-40">
      <div className="home-width flex h-14 items-center justify-between gap-3 lg:h-16">
        <Brand />
        <div className="flex items-center gap-2 sm:gap-5">
          <Navigation />
          <div className="hidden sm:flex">
            <ThemeSwitch />
          </div>
          <Action href={routes.overview}>Dashboard</Action>
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger
              render={
                <Button
                  variant="ghost"
                  size="icon"
                  className="lg:hidden"
                  aria-label="Open navigation"
                />
              }
            >
              <Menu aria-hidden />
            </SheetTrigger>
            <SheetContent>
              <SheetHeader>
                <SheetTitle>Kasauti</SheetTitle>
              </SheetHeader>
              <Navigation close={() => setOpen(false)} />
              <div className="px-5 sm:hidden">
                <ThemeSwitch />
              </div>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  )
}
