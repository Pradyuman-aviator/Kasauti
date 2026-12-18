import { pageMetadata } from "@/lib/seo"
import { PageHeader } from "@/dashboard/components/dashboard/page-header"
import Verifier from "@/dashboard/features/verify/verifier"
import "@/dashboard/features/tools.css"

export const metadata = pageMetadata("verifier")

export default function Page() {
  return (
    <>
      <PageHeader
        title="Attestation verifier"
        description="Check a signed configuration in your browser. Pasted data stays on this device."
        action={
          <a
            className="text-sm underline underline-offset-4"
            href="/verify/offline.html"
            download="kasauti-verifier.html"
          >
            Download offline verifier
          </a>
        }
      />
      <Verifier />
    </>
  )
}
