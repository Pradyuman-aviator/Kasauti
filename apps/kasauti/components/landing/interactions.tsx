"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useTheme } from "next-themes";
import { IconDeviceDesktop, IconMoon, IconSun } from "@tabler/icons-react";
import { RadioGroup } from "@base-ui/react/radio-group";
import { Radio } from "@base-ui/react/radio";

const themes = [
  { value: "system", label: "System", icon: IconDeviceDesktop },
  { value: "light", label: "Light", icon: IconSun },
  { value: "dark", label: "Dark", icon: IconMoon },
] as const;

const subscribe = () => () => {};
const getClientSnapshot = () => true;
const getServerSnapshot = () => false;

export function ThemeSwitch() {
  const { theme, setTheme } = useTheme();
  const mounted = useSyncExternalStore(subscribe, getClientSnapshot, getServerSnapshot);
  return (
    <RadioGroup
      aria-label="Color theme"
      className="theme-switch"
      value={mounted ? theme ?? "system" : "system"}
      onValueChange={setTheme}
    >
      {themes.map(({ value, label, icon: Icon }) => (
        <Radio.Root key={value} value={value} aria-label={label} title={label} className="theme-option">
          <Icon size={17} aria-hidden />
        </Radio.Root>
      ))}
    </RadioGroup>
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
