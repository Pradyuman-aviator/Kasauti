import { IsoBox } from "./iso-box"
import { iso } from "./iso-math"

interface RigRepairGateProps {
  active: boolean
  lift: number // 0..1 how far the conflicting edit pin is lifted
}

export function RigRepairGate({ active, lift }: RigRepairGateProps) {
  const gx = 166
  const pinLiftZ = 52 + lift * 22

  const pins = [
    { dx: 8, dy: 64, kept: true },
    { dx: 20, dy: 68, kept: true },
    { dx: 32, dy: 72, kept: false }, // The 1 conflicting edit lifted out
    { dx: 44, dy: 76, kept: true },
  ]

  // Knurled thumbwheel on the side of the gate
  const wheelCenter = iso(gx + 28, 125, 38)

  return (
    <g aria-label="Repair selector gate and edit pins">
      {/* Gate housing */}
      <IsoBox x={gx} y={54} z={22} w={58} d={70} h={26} tone="mid" />
      <IsoBox x={gx + 4} y={58} z={48} w={50} d={62} h={4} tone="hi" />

      {/* Vertical guide stem under the lifted conflicting edit pin */}
      {(() => {
        const base = iso(gx + 36, 76, 52)
        const top = iso(gx + 36, 76, pinLiftZ)
        return (
          <line
            x1={base.x}
            y1={base.y}
            x2={top.x}
            y2={top.y}
            stroke="color-mix(in oklab, var(--foreground) 45%, transparent)"
            strokeWidth={1.2}
          />
        )
      })()}

      {/* Edit pins: 3 stay seated (153 kept), 1 conflicting pin lifts out */}
      {pins.map(({ dx, dy, kept }, idx) => (
        <g
          key={idx}
          className="transition-transform duration-500 motion-reduce:transition-none"
          style={{ transform: `translateY(${kept ? 0 : 52 - pinLiftZ}px)` }}
        >
          <IsoBox
            x={gx + dx}
            y={dy}
            z={52}
            w={8}
            d={8}
            h={kept ? 14 : 20}
            tone={kept ? "hi" : active ? "lit" : "hi"}
          />
        </g>
      ))}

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
