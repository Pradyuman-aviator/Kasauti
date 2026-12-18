import type { MetadataRoute } from "next"
import { pages, site } from "@/lib/seo"

export const dynamic = "force-static"

export default function sitemap(): MetadataRoute.Sitemap {
  return Object.values(pages).map(([path]) => ({
    url: new URL(path, site).href,
  }))
}
