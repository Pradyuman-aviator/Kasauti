"use client";

import { useEffect, useRef, useState } from "react";
import { useTheme } from "next-themes";
import { IconDeviceDesktop } from "@tabler/icons-react";

export function ThemeSwitch() {
  const { theme, setTheme } = useTheme();
  const Icon = IconDeviceDesktop;
  return (
    <label className="theme-switch" suppressHydrationWarning>
      <span aria-hidden suppressHydrationWarning><Icon size={18} /></span>
      <select aria-label="Color theme" value={theme ?? "system"} onChange={(event) => setTheme(event.target.value)} suppressHydrationWarning>
        <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
      </select>
    </label>
  );
}

export function TaglineReveal() {
  const target = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    if (!target.current || !("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) { setVisible(true); observer.disconnect(); }
    }, { threshold: 0.35 });
    observer.observe(target.current);
    return () => observer.disconnect();
  }, []);
  return <section className="public-tagline" ref={target} data-reveal={visible || undefined}>
    <h2>{["See what your config changes.", "Keep the proof with the rollout."].map((line, row) =>
      <span className="tagline-line" key={line}>{line.split(" ").map((word, index) =>
        <span key={word} style={{ animationDelay: `${(row * 5 + index) * 55}ms` }}>{word}{" "}</span>
      )}</span>
    )}</h2>
  </section>;
}
