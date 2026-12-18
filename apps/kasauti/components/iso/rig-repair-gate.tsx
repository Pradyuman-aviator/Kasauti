import { IsoBox } from "./iso-box"
import { iso } from "./iso-math"

import type { RepairField } from "./rig-motion"

export function RigRepairGate({ selected }: { selected: RepairField[] }) {
  const gx = 166
  const pins = [
    { dx: 8, dy: 64, field: "velocity_limit_per_hour" },
    { dx: 20, dy: 68, field: null },
    { dx: 32, dy: 72, field: null },
    { dx: 44, dy: 76, field: "fallback" },
  ] as const

  // Knurled thumbwheel on the side of the gate
  const wheelCenter = iso(gx + 28, 125, 38)

  return (
    <g aria-label="Repair selector gate and edit pins">
      {/* Gate housing */}
      <IsoBox x={gx} y={54} z={22} w={58} d={70} h={26} tone="mid" />
      <IsoBox x={gx + 4} y={58} z={48} w={50} d={62} h={4} tone="hi" />

      {/* The stem scales from its socket with exactly the same timing as the pin. */}
      {pins.map(({ dx, dy, field }) => {
        const raised = field !== null && selected.includes(field)
        const base = iso(gx + dx + 4, dy + 4, 52)
        const lift = base.y - iso(gx + dx + 4, dy + 4, 74).y
        return (
          <g key={dx} data-pin={field}>
            {field && (
              <line
                className="rig-pin"
                data-raised={raised || undefined}
                x1={base.x}
                y1={base.y}
                x2={base.x}
                y2={base.y - lift}
                stroke="var(--foreground)"
                strokeWidth={2}
                style={{
                  transformOrigin: `${base.x}px ${base.y}px`,
                  transform: `scaleY(${raised ? 1 : 0})`,
                }}
              />
            )}
            <g
              className="rig-pin"
              data-raised={raised || undefined}
              style={{ transform: `translateY(${raised ? -lift : 0}px)` }}
            >
              <IsoBox
                x={gx + dx}
                y={dy}
                z={52}
                w={8}
                d={8}
                h={field ? 20 : 14}
                tone={raised ? "lit" : "hi"}
              />
            </g>
          </g>
        )
      })}

      {/* Knurled thumbwheel */}
      <circle
        cx={wheelCenter.x}
        cy={wheelCenter.y}
        r={9}
        fill="color-mix(in oklab, var(--foreground) 14%, var(--card))"
        stroke="color-mix(in oklab, var(--foreground) 45%, transparent)"
        strokeWidth={1.1}
      />
      <circle
        cx={wheelCenter.x}
        cy={wheelCenter.y}
        r={3}
        fill="var(--foreground)"
      />
    </g>
  )
}
