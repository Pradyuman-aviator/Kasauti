import Link from "next/link"
import { ShieldCheck } from "@/lib/icons"
import type { ReactNode } from "react"
import { Button } from "@/dashboard-ui/button"

export function Brand() {
  return (
    <Link
      href="/"
      aria-label="Kasauti home"
      className="inline-flex items-center gap-2 font-semibold tracking-tight"
    >
      <span className="grid size-7 place-items-center rounded-lg bg-foreground text-background">
        <ShieldCheck size={18} aria-hidden />
      </span>
      <strong className="font-semibold">Kasauti</strong>
    </Link>
  )
}

export function Action({
  href,
  children,
  variant = "default",
}: {
  href: string
  children: ReactNode
  variant?: "default" | "outline" | "ghost"
}) {
  return (
    <Button
      variant={variant}
      nativeButton={false}
      render={
        href.startsWith("/playground/") || href.startsWith("/verify/") ? (
          <a href={href} />
        ) : (
          <Link href={href} />
        )
      }
    >
      {children}
    </Button>
  )
}
