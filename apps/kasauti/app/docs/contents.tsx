"use client"

import { useEffect, useState, useRef } from "react"
import { Down } from "@/lib/icons"
import { Button } from "@/dashboard-ui/button"

export function Contents({
  items,
}: {
  items: { id: string; label: string }[]
}) {
  const [current, setCurrent] = useState(items[0].id)
  const [open, setOpen] = useState(false)
  const toggle = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    const sections = items.map(({ id }) => document.getElementById(id))
    function update() {
      const bottom =
        window.scrollY + window.innerHeight >=
        document.documentElement.scrollHeight - 2
      const active = sections
        .filter((s) => s && s.getBoundingClientRect().top <= 110)
        .at(-1)
      setCurrent(
        bottom ? items[items.length - 1].id : (active?.id ?? items[0].id)
      )
    }
    update()
    window.addEventListener("scroll", update, { passive: true })
    window.addEventListener("resize", update)
    return () => {
      window.removeEventListener("scroll", update)
      window.removeEventListener("resize", update)
    }
  }, [items])
  return (
    <aside
      className="guide-contents"
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          setOpen(false)
          toggle.current?.focus()
        }
      }}
    >
      <p className="mb-4 hidden text-sm font-medium lg:block">On this page</p>
      <Button
        ref={toggle}
        className="w-full justify-between lg:hidden"
        variant="outline"
        aria-expanded={open}
        aria-controls="guide-links"
        onClick={() => setOpen(!open)}
      >
        On this page <Down className={open ? "rotate-180" : ""} aria-hidden />
      </Button>
      <nav
        id="guide-links"
        aria-label="On this page"
        className={open ? "grid" : "hidden lg:grid"}
      >
        {items.map(({ id, label }, i) => (
          <a
            key={id}
            href={"#" + id}
            aria-current={current === id ? "location" : undefined}
            onClick={() => {
              setOpen(false)
              requestAnimationFrame(() =>
                document.getElementById(id)?.focus({ preventScroll: true })
              )
            }}
          >
            <span className="font-mono text-xs">0{i + 1}</span>
            {label}
          </a>
        ))}
      </nav>
    </aside>
  )
}
