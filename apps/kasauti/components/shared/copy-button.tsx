"use client"
import { useEffect, useState } from "react"
import { Button } from "@/dashboard-ui/button"
import { Copy, Copied, Warning } from "@/lib/icons"

export function CopyButton({ value, label }: { value: string; label: string }) {
  const [message, setMessage] = useState("")
  useEffect(() => {
    if (!message) return
    const timer = setTimeout(() => setMessage(""), 2200)
    return () => clearTimeout(timer)
  }, [message])
  const Icon = message === "Copied" ? Copied : message ? Warning : Copy
  return (
    <span className="relative shrink-0">
      <Button
        variant="ghost"
        size="icon"
        aria-label={"Copy " + label}
        title={"Copy " + label}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(value)
            setMessage("Copied")
          } catch {
            setMessage("Copy failed")
          }
        }}
      >
        <Icon aria-hidden />
      </Button>
      <span
        role="status"
        className="absolute right-0 bottom-full z-10 rounded bg-foreground px-2 py-1 text-xs whitespace-nowrap text-background empty:hidden"
      >
        {message}
      </span>
    </span>
  )
}
