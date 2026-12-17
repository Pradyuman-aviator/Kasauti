import { IsoBox } from "./iso-box"
import { iso } from "./iso-math"

interface RigVerifySealProps {
  active: boolean
  press: number // 0..1 stamp engagement
}

export function RigVerifySeal({ active, press }: RigVerifySealProps) {
  const sx = 258
  const stampZ = 56
  const sealDot = iso(sx + 28, 88, 82)

  return (
    <g aria-label="Cryptographic attestation seal">
      {/* Anvil pedestal & attestation pad */}
      <IsoBox x={sx} y={54} z={22} w={56} d={68} h={16} tone="mid" />
      <IsoBox
        x={sx + 10}
        y={64}
        z={38}
        w={36}
        d={48}
        h={4}
        tone={active && press > 0.75 ? "lit" : "hi"}
      />

      <g
        className="transition-transform duration-500 ease-out motion-reduce:transition-none"
        style={{ transform: `translateY(${-14 * press}px)` }}
      >
        <IsoBox x={sx + 24} y={84} z={68} w={8} d={8} h={20} tone="mid" />
        <IsoBox
          x={sx + 18}
          y={78}
          z={stampZ}
          w={20}
          d={20}
          h={12}
          tone={active ? "lit" : "hi"}
        />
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
        fill={
          active
            ? "var(--ks-pass)"
            : "color-mix(in oklab, var(--foreground) 40%, transparent)"
        }
      />
    </g>
  )
}
