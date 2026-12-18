import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  trailingSlash: true,
  images: { unoptimized: true },
  ...(process.env.NODE_ENV === "development"
    ? {
        async redirects() {
          return ["playground", "verify"].map((tool) => ({
            source: `/${tool}/index.html`,
            destination: `/${tool}/`,
            permanent: false,
          }))
        },
        async rewrites() {
          return [
            {
              source: "/api/playground/:action/",
              destination: "http://127.0.0.1:8787/api/playground/:action",
            },
          ]
        },
      }
    : { output: "export" as const }),
}

export default nextConfig
