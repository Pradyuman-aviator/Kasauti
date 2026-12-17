import type { Metadata } from "next";
import { Bricolage_Grotesque, Inter, Geist_Mono } from "next/font/google";

import "./globals.css";
import "@/components/landing/landing.css";
import { Providers } from "@/components/providers";

// Inter with its optical-size axis: Fluid Functionalism animates a label's
// weight together with opsz, so it gets bolder without getting wider. Without
// the axis (or with a static Inter) weight changes shift the layout.
const inter = Inter({ subsets: ["latin"], axes: ["opsz"], variable: "--font-sans" });
const mono = Geist_Mono({ subsets: ["latin"], variable: "--font-mono" });
// Headings only: a variable grotesk with optical sizing, so display sizes get their own cut.
const display = Bricolage_Grotesque({ subsets: ["latin"], axes: ["opsz", "wdth"], variable: "--font-display" });

export const metadata: Metadata = {
  title: { default: "Kasauti — Verify config changes before deployment", template: "%s · Kasauti" },
  description: "Replay a proposed configuration change, inspect its impact, and verify a repair before AWS AppConfig deployment.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${inter.variable} ${mono.variable} ${display.variable} font-sans antialiased`}
    >
      <head><link rel="stylesheet" href="/kasauti-theme.css" /></head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
