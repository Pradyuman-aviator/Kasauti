import Landing from "@/components/landing/landing"
import { repository } from "@/components/landing/content"
import { pageMetadata, pages, site } from "@/lib/seo"

export const metadata = pageMetadata("home")

const project = {
  "@context": "https://schema.org",
  "@type": "SoftwareSourceCode",
  name: "Kasauti",
  url: site.href,
  description: pages.home[2],
  codeRepository: repository,
  programmingLanguage: ["Python", "TypeScript"],
  image: new URL("/kasauti-og.png", site).href,
}

export default function Home() {
  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify(project).replace(/</g, "\\u003c"),
        }}
      />
      <Landing />
    </>
  )
}
