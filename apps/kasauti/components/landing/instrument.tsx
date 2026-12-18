import { IsoBox } from "@/components/iso/iso-box"
import { RigRepairGate } from "@/components/iso/rig-repair-gate"
import { RigReplayCarriage } from "@/components/iso/rig-replay-carriage"
import { iso } from "@/components/iso/iso-math"

import type { RepairField } from "@/components/iso/rig-motion"

type InstrumentProps = { instant: boolean } & (
  | { kind: "compare" | "gate"; active: boolean }
  | { kind: "repair"; selected: RepairField | null }
)

export function InstrumentPanel({
  children,
  status,
  ...props
}: InstrumentProps & {
  children: React.ReactNode
  status: React.ReactNode
}) {
  return (
    <figure className="flex flex-col items-center gap-4">
      <Instrument {...props} />
      <div className="flex flex-wrap justify-center gap-2">{children}</div>
      <figcaption className="min-h-8 text-center font-mono text-xs">
        <span role="status">{status}</span>
      </figcaption>
    </figure>
  )
}

function Instrument(props: InstrumentProps) {
  return (
    <svg
      data-instant={props.instant || undefined}
      data-instrument=""
      aria-hidden
      viewBox="294 57 250 200"
      className="mx-auto h-44 w-full sm:h-52"
    >
      {[8, 122].map((x) =>
        [8, 102].map((y) => (
          <IsoBox
            key={x + "-" + y}
            x={x}
            y={y}
            z={0}
            w={12}
            d={10}
            h={9}
            tone="hi"
          />
        ))
      )}
      <IsoBox x={0} y={0} z={9} w={140} d={120} h={13} tone="lo" />
      {[7, 133].map((x) =>
        [7, 113].map((y) => {
          const p = iso(x, y, 22)
          return (
            <ellipse
              key={x + "-" + y}
              cx={p.x}
              cy={p.y}
              rx={3}
              ry={1.6}
              stroke="var(--muted-foreground)"
              fill="var(--card)"
            />
          )
        })
      )}
      {props.kind === "compare" ? (
        <>
          {[9, 95].map((y) => (
            <g key={y}>
              <IsoBox x={12} y={y} z={22} w={116} d={12} h={6} />
              {[8, 120].map((x) => (
                <IsoBox
                  key={x}
                  x={x}
                  y={y - 2}
                  z={28}
                  w={12}
                  d={16}
                  h={12}
                  tone="hi"
                />
              ))}
            </g>
          ))}
          <g transform="translate(19.05 -16)">
            <RigReplayCarriage
              active={props.active}
              sweep={props.active ? 0.64 : 0.1}
              deflection={props.active ? 0.96 : 0.08}
            />
          </g>
        </>
      ) : props.kind === "repair" ? (
        <>
          {[36, 88].map((x) => (
            <IsoBox key={x} x={x} y={12} z={22} w={14} d={13} h={4} />
          ))}
          <g transform="translate(-83.14 -77)">
            <RigRepairGate selected={props.selected} />
          </g>
        </>
      ) : (
        <Latch open={props.active} />
      )}
    </svg>
  )
}

function Latch({ open }: { open: boolean }) {
  return (
    <>
      {[18, 93].map((x) => (
        <IsoBox key={x} x={x} y={35} z={22} w={29} d={50} h={6} tone="hi" />
      ))}
      <g
        className="rig-latch"
        data-open={open || undefined}
        style={{ transform: open ? "translate(-17.32px,-10px)" : "none" }}
      >
        <IsoBox x={34} y={52} z={28} w={75} d={16} h={13} tone="lit" />
        <IsoBox x={74} y={55} z={41} w={10} d={10} h={24} />
        <IsoBox x={70} y={51} z={65} w={18} d={18} h={8} tone="hi" />
      </g>
      {[18, 93].map((x) => (
        <g key={x}>
          {[40, 68].map((y) => (
            <IsoBox key={y} x={x} y={y} z={28} w={29} d={12} h={16} />
          ))}
          <IsoBox x={x} y={40} z={44} w={29} d={40} h={7} tone="lo" />
          {[45, 72].map((y) => (
            <IsoBox
              key={y}
              x={x + 11}
              y={y}
              z={51}
              w={6}
              d={4}
              h={2}
              tone="hi"
            />
          ))}
        </g>
      ))}
    </>
  )
}
