import { IsoBox } from "./iso-box"
import { iso } from "./iso-math"

import { padHeight, padZ, pressTravel, stampZ } from "./rig-motion"

export function RigVerifySeal({ pressed }: { pressed: boolean }) {
  const sx = 258
  const sealDot = iso(sx + 28, 88, 82)

  return (
    <g aria-label="Re-verification stamp">
      {/* Anvil pedestal & verification pad */}
      <IsoBox x={sx} y={54} z={22} w={56} d={68} h={16} tone="mid" />
      <IsoBox
        x={sx + 10}
        y={64}
        z={padZ}
        w={36}
        d={48}
        h={padHeight}
        tone="hi"
      />

      <g
        className="rig-stamp"
        data-pressed={pressed || undefined}
        style={{ transform: `translateY(${pressed ? pressTravel : 0}px)` }}
      >
        <IsoBox x={sx + 24} y={84} z={68} w={8} d={8} h={20} tone="mid" />
        <IsoBox x={sx + 18} y={78} z={stampZ} w={20} d={20} h={12} tone="mid" />
      </g>
      {/* Gantry arch */}
      <IsoBox x={sx + 6} y={48} z={22} w={10} d={12} h={52} tone="mid" />
      <IsoBox x={sx + 6} y={116} z={22} w={10} d={12} h={52} tone="mid" />
      <IsoBox x={sx + 4} y={48} z={74} w={44} d={80} h={8} tone="hi" />

      {/* Status indicator dot on top of stamp */}
      <circle
        cx={sealDot.x}
        cy={sealDot.y}
        r={4}
        fill="color-mix(in oklab, var(--foreground) 25%, transparent)"
      />
      <circle
        className="rig-contact"
        data-pressed={pressed || undefined}
        cx={sealDot.x}
        cy={sealDot.y}
        r={5}
        fill="var(--ks-pass)"
        opacity={pressed ? 1 : 0}
      />
    </g>
  )
}
