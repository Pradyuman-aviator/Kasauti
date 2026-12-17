import Link from "next/link"
import Image from "next/image"
import type { ReactNode } from "react"
import { Button } from "@/dashboard-ui/button"

export function Brand() {
  return (
    <Link
      href="/"
      aria-label="Kasauti home"
      className="inline-flex items-center gap-2 font-semibold tracking-tight"
    >
      <Image src="/kasauti.svg" alt="" width={32} height={32} unoptimized />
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
