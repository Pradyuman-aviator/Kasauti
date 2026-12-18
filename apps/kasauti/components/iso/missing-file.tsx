"use client"

import { useSelection } from "@/components/iso/use-selection"
import { IsoBox as Box } from "./iso-box"
import { iso, pts } from "./iso-math"

function DrawerFront({ z, active = false }: { z: number; active?: boolean }) {
  const label = iso(70, 123, z + 30)
  return (
    <g>
      <Box x={5} y={116} z={z} w={130} d={5} h={42} tone="lo" />
      <Box x={47} y={121} z={z + 22} w={46} d={2} h={16} tone="hi" />
      <g transform={`matrix(.866 .5 0 1 ${label.x} ${label.y})`}>
        <rect
          x={-20}
          y={-6}
          width={40}
          height={12}
          fill={active ? "var(--fluid-accent)" : "var(--card)"}
        />
        {active ? (
          <text
            textAnchor="middle"
            y={4}
            fontSize={11}
            fontWeight="bold"
            fontFamily="monospace"
            fill="var(--ks-panel)"
          >
            404
          </text>
        ) : (
          <path
            d="M-15 -2h30v1h-30z M-15 1h19v1h-19z"
            fill="var(--foreground)"
            opacity=".45"
          />
        )}
      </g>
      {[46, 88].map((x) => (
        <Box key={x} x={x} y={121} z={z + 9} w={6} d={9} h={6} tone="hi" />
      ))}
      <Box x={44} y={130} z={z + 8} w={52} d={5} h={8} tone="lit" />
    </g>
  )
}

export function MissingFile() {
  const { value: open, select, instant } = useSelection(true)
  const travel = 80 * Math.cos(Math.PI / 6)
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-label="File drawer 404"
      onClick={(event) => select(!open, event)}
      className="group w-full max-w-[22rem] cursor-pointer rounded-2xl bg-transparent p-4 text-xs text-[var(--ks-quiet)] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--ks-accent)]"
    >
      <span className="flex justify-between font-mono">
        <span>Fig. 404</span>
        <span>File index</span>
      </span>
      <svg
        data-instrument=""
        data-instant={instant || undefined}
        aria-hidden="true"
        viewBox="200 -63 365 340"
        className="mx-auto max-h-[38svh] w-full"
      >
        <polygon
          points={pts([iso(0, 0), iso(140, 0), iso(140, 116), iso(0, 116)])}
          fill="var(--foreground)"
          opacity=".18"
          style={{ filter: "blur(7px)" }}
        />
        {[8, 118].map((x) =>
          [8, 94].map((y) => (
            <Box
              key={x + "-" + y}
              x={x}
              y={y}
              z={0}
              w={14}
              d={14}
              h={8}
              tone="lit"
            />
          ))
        )}
        <Box x={2} y={2} z={8} w={136} d={112} h={6} tone="hi" />
        <Box x={0} y={0} z={14} w={140} d={116} h={142} />
        {Array.from({ length: 8 }, (_, i) => (
          <Box
            key={i}
            x={140}
            y={18 + i * 5}
            z={116}
            w={1}
            d={2}
            h={24}
            tone="hi"
            strokeWidth={0.5}
          />
        ))}
        <Box x={-1} y={-1} z={156} w={142} d={118} h={5} tone="lo" />
        {[7, 133].map((x) =>
          [7, 109].map((y) => (
            <Box
              key={x + "-" + y}
              x={x - 2}
              y={y - 2}
              z={161}
              w={4}
              d={4}
              h={1}
              tone="hi"
            />
          ))
        )}
        <polygon
          points={pts([
            iso(4, 116, 16),
            iso(136, 116, 16),
            iso(136, 116, 154),
            iso(4, 116, 154),
          ])}
          fill="var(--foreground)"
        />
        <DrawerFront z={18} />
        <DrawerFront z={64} />
        {/* Clip the sliding tray at the cabinet opening, keeping its front in view. */}
        <clipPath id="drawer-opening">
          <polygon
            points={pts([
              iso(0, 116, 154),
              iso(140, 116, 154),
              iso(140, 116, 0),
              iso(-110, 116, -130),
              iso(-110, 116, 154),
            ])}
          />
        </clipPath>
        <g clipPath="url(#drawer-opening)">
          <g
            className="rig-drawer"
            style={{
              transform: open
                ? `translate(${-travel}px,40px)`
                : "translate(0px,0px)",
            }}
          >
            <Box x={9} y={36} z={112} w={122} d={80} h={4} tone="hi" />
            {[9, 127].map((x) => (
              <Box key={x} x={x} y={36} z={116} w={4} d={80} h={26} />
            ))}
            <Box x={131} y={36} z={119} w={2} d={78} h={9} tone="hi" />
            <Box x={133} y={36} z={121} w={1} d={74} h={5} tone="lo" />
            {[43, 103].map((y) => (
              <Box key={y} x={134} y={y} z={122} w={1} d={3} h={3} tone="lit" />
            ))}
            <DrawerFront z={110} active />
          </g>
        </g>
      </svg>
      <span className="flex items-center justify-between">
        <span className="group-hover:underline">
          {open ? "Close" : "Open"} drawer
        </span>
        <span className="font-mono text-[var(--ks-accent)]">
          {open ? "0 files" : "Closed"}
        </span>
      </span>
    </button>
  )
}
