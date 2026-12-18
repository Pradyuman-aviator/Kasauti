"use client"
import { useState } from "react"
import { Button } from "@/dashboard-ui/button"

export function Copy({ value }: { value: string }) {
  const [status, set] = useState("Copy")
  return (
    <Button
      size="xs"
      variant="outline"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value)
          set("Copied")
        } catch {
          set("Copy failed")
        }
        setTimeout(() => set("Copy"), 1800)
      }}
    >
      {status}
    </Button>
  )
}
export function CodeField({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string
  value: string
  onChange: (s: string) => void
  placeholder: string
}) {
  return (
    <label className="tool-field">
      {label}
      <textarea
        spellCheck={false}
        autoComplete="off"
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  )
}
