import { ArrowRight } from "@/lib/icons"
import { Action } from "@/components/shared/navigation"
import { demo, routes } from "@/lib/routes"
import type { ReactNode } from "react"

export function DemoActions({ docs = false }: { docs?: boolean }) {
  return (
    <div className="flex flex-wrap gap-2">
      <Action href={demo}>
        Run the demo <ArrowRight data-icon="inline-end" aria-hidden />
      </Action>
      <Action variant="outline" href={docs ? routes.docs : routes.overview}>
        {docs ? "Read the docs" : "View dashboard"}
      </Action>
    </div>
  )
}

export function Feature({
  id,
  label,
  title,
  children,
  visual,
  reverse = false,
}: {
  id: string
  label: string
  title: string
  children: ReactNode
  visual: ReactNode
  reverse?: boolean
}) {
  return (
    <section
      id={id}
      aria-labelledby={id + "-title"}
      className="home-section grid items-center gap-8 lg:grid-cols-2 lg:gap-20"
    >
      <div className={reverse ? "lg:order-last" : ""}>
        <p className="home-label">{label}</p>
        <h2 id={id + "-title"}>{title}</h2>
        <div className="mt-5 flex max-w-lg flex-col items-start gap-5 leading-7 text-muted-foreground">
          {children}
        </div>
      </div>
      <div className="min-w-0">{visual}</div>
    </section>
  )
}
