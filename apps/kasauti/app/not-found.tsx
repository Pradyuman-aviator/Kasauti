import { Action } from "@/components/shared/navigation"
import { routes } from "@/lib/routes"
import { ArrowRight } from "@/lib/icons"
import { MissingFile } from "@/components/iso/missing-file"

export const metadata = { title: "Page not found" }

export default function NotFound() {
  return (
    <main className="grid min-h-dvh place-items-center bg-[var(--ks-paper)] px-5 py-10 text-[var(--ks-ink)]">
      <div className="flex w-full max-w-4xl flex-col items-center justify-center gap-8 md:flex-row md:gap-14">
        <MissingFile />
        <section className="text-center md:text-left">
          <p className="font-mono text-sm font-medium text-[var(--ks-accent)]">
            Kasauti / 404
          </p>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight lg:text-5xl">
            Page not found
          </h1>
          <p className="mt-4 max-w-sm leading-7 text-pretty text-[var(--ks-quiet)]">
            This page may have moved, or the link may be incorrect.
          </p>
          <div className="mt-7 flex flex-wrap items-center justify-center gap-2 md:justify-start">
            <Action href={routes.overview}>
              Open dashboard <ArrowRight data-icon="inline-end" aria-hidden />
            </Action>
            <Action variant="ghost" href="/">
              Back home
            </Action>
          </div>
        </section>
      </div>
    </main>
  )
}
