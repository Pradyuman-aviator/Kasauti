import { pageMetadata } from "@/lib/seo"
import { Suspense } from "react"
import { PageHeader } from "@/dashboard/components/dashboard/page-header"
import Playground from "@/dashboard/features/playground/playground"
import "@/dashboard/features/tools.css"

export const metadata = pageMetadata("playground")

export default function Page() {
  return (
    <>
      <PageHeader
        title="Playground"
        description="Edit a configuration and measure its effect on simulated traffic."
      />
      <Suspense fallback={<p>Loading scenarios…</p>}>
        <Playground />
      </Suspense>
    </>
  )
}
