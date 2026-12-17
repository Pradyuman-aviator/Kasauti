import { IsoBox } from "./iso-box"
import { iso } from "./iso-math"

interface RigReplayCarriageProps {
  active: boolean
  sweep: number // 0..1 eased position along rails
  deflection: number // 0..1 dial needle angle
}

export function RigReplayCarriage({
  active,
  sweep,
  deflection,
}: RigReplayCarriageProps) {
  const cx = 54
  const travel = iso(sweep * 52, 0, 0, 0, 0)
  const dialCenter = iso(cx + 20, 86, 62)
  return (
    <g
      className="transition-transform duration-700 ease-out motion-reduce:transition-none"
      style={{ transform: `translate(${travel.x}px,${travel.y}px)` }}
      aria-label="Dual-channel replay carriage and differential gauge"
    >
      {/* Rear carriage (v42 baseline) */}
      <IsoBox x={cx} y={36} z={28} w={42} d={18} h={16} tone="hi" />
      <IsoBox x={cx + 8} y={40} z={44} w={26} d={10} h={8} tone="mid" />

      {/* Front carriage (v43 candidate) */}
      <IsoBox x={cx} y={122} z={28} w={42} d={18} h={16} tone="hi" />
      <IsoBox
        x={cx + 8}
        y={126}
        z={44}
        w={26}
        d={10}
        h={8}
        tone={active ? "lit" : "mid"}
      />

      {/* Cross-bridge tying both channels */}
      <IsoBox x={cx + 12} y={54} z={34} w={18} d={68} h={8} tone="hi" />

      {/* Differential dial housing */}
      <IsoBox x={cx + 8} y={74} z={42} w={24} d={24} h={16} tone="hi" />
      <circle
        cx={dialCenter.x}
        cy={dialCenter.y}
        r={14}
        fill="var(--card)"
        stroke="color-mix(in oklab, var(--foreground) 45%, transparent)"
        strokeWidth={1.2}
      />
      {/* Dial ticks */}
      {Array.from({ length: 13 }, (_, i) => (i - 6) / 8).map((t, idx) => {
        const a = -Math.PI * 0.5 + t * Math.PI * 0.65
        const p1 = {
          x: dialCenter.x + Math.cos(a) * 9.5,
          y: dialCenter.y + Math.sin(a) * 9.5,
        }
        const p2 = {
          x: dialCenter.x + Math.cos(a) * 12.5,
          y: dialCenter.y + Math.sin(a) * 12.5,
        }
        return (
          <line
            key={idx}
            x1={p1.x}
            y1={p1.y}
            x2={p2.x}
            y2={p2.y}
            stroke="color-mix(in oklab, var(--foreground) 45%, transparent)"
            strokeWidth={1}
          />
        )
      })}
      {/* Live differential needle */}
      <line
        x1={dialCenter.x}
        y1={dialCenter.y}
        x2={dialCenter.x}
        y2={dialCenter.y - 11}
        className="transition-transform duration-500 motion-reduce:transition-none"
        style={{
          transformOrigin: `${dialCenter.x}px ${dialCenter.y}px`,
          transform: `rotate(${(deflection - 0.5) * 156}deg)`,
        }}
        stroke="var(--fluid-accent)"
        strokeWidth={1.6}
        strokeLinecap="round"
      />
      <circle
        cx={dialCenter.x}
        cy={dialCenter.y}
        r={2.2}
        fill="var(--foreground)"
      />
    </g>
  )
}
