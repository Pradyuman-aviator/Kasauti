import { IsoBox } from "./iso-box";
import { iso, pts } from "./iso-math";

export function RigBase() {
  const feet: [number, number][] = [
    [10, 10],
    [350, 10],
    [10, 165],
    [350, 165],
  ];

  const screws: [number, number][] = [
    [14, 14],
    [366, 14],
    [14, 176],
    [366, 176],
  ];

  const groove = pts([
    iso(8, 8, 22),
    iso(372, 8, 22),
    iso(372, 182, 22),
    iso(8, 182, 22),
  ]);

  const ticks = Array.from({ length: 24 }, (_, i) => {
    const tx = 44 + i * 12;
    const isMajor = i % 5 === 0;
    const p1 = iso(tx, 40, 28);
    const p2 = iso(tx, 40 - (isMajor ? 6 : 3.5), 28);
    return { tx, isMajor, p1, p2 };
  });

  const labelLines = [0, 1, 2].map((idx) => {
    const ly = 160 + idx * 5;
    return {
      idx,
      a: iso(24, ly, 22.5),
      b: iso(62 - idx * 8, ly, 22.5),
    };
  });

  return (
    <g aria-label="Bench base and guide rails">
      {/* Soft shadow halo */}
      <polygon
        points={pts([iso(-6, -6, 0), iso(386, -6, 0), iso(386, 196, 0), iso(-6, 196, 0)])}
        fill="color-mix(in oklab, var(--foreground) 5%, transparent)"
      />

      {/* Four rubber feet */}
      {feet.map(([fx, fy], i) => (
        <IsoBox key={i} x={fx} y={fy} z={0} w={20} d={15} h={8} tone="lo" />
      ))}

      {/* Main slotted bench plate */}
      <IsoBox x={0} y={0} z={8} w={380} d={190} h={14} tone="lo" />

      {/* Perimeter groove */}
      <polygon
        points={groove}
        fill="none"
        stroke="color-mix(in oklab, var(--foreground) 15%, transparent)"
        strokeWidth={1}
      />

      {/* Corner socket screws */}
      {screws.map(([sx, sy], i) => {
        const c = iso(sx, sy, 22.2);
        return (
          <g key={i}>
            <circle cx={c.x} cy={c.y} r={3} fill="none" stroke="color-mix(in oklab, var(--foreground) 25%, transparent)" strokeWidth={0.8} />
            <circle cx={c.x} cy={c.y} r={1.2} fill="color-mix(in oklab, var(--foreground) 45%, transparent)" />
          </g>
        );
      })}

      {/* Engraved label plate with 3 rule lines */}
      <IsoBox x={18} y={154} z={22} w={54} d={20} h={1.5} tone="mid" />
      {labelLines.map(({ idx, a, b }) => (
        <line
          key={idx}
          x1={a.x}
          y1={a.y}
          x2={b.x}
          y2={b.y}
          stroke="color-mix(in oklab, var(--foreground) 38%, transparent)"
          strokeWidth={1}
        />
      ))}

      {/* End-stop posts & twin parallel guide rails (v42 & v43 channels) */}
      <IsoBox x={26} y={36} z={22} w={14} d={18} h={18} tone="mid" />
      <IsoBox x={26} y={122} z={22} w={14} d={18} h={18} tone="mid" />
      <IsoBox x={338} y={36} z={22} w={14} d={18} h={18} tone="mid" />
      <IsoBox x={338} y={122} z={22} w={14} d={18} h={18} tone="mid" />

      {/* Channel markers (v42 baseline / v43 candidate) */}
      {(() => {
        const p42 = iso(33, 45, 42);
        const p43 = iso(33, 131, 42);
        return (
          <g className="font-mono text-[9px] font-medium" fill="color-mix(in oklab, var(--foreground) 65%, transparent)">
            <text x={p42.x} y={p42.y + 3} textAnchor="middle">v42</text>
            <text x={p43.x} y={p43.y + 3} textAnchor="middle">v43</text>
          </g>
        );
      })()}

      {/* Front & rear rails */}
      <IsoBox x={40} y={40} z={22} w={298} d={10} h={6} tone="mid" />
      <IsoBox x={40} y={126} z={22} w={298} d={10} h={6} tone="mid" />

      {/* Ruler ticks along front rail */}
      {ticks.map(({ tx, isMajor, p1, p2 }) => (
        <line
          key={tx}
          x1={p1.x}
          y1={p1.y}
          x2={p2.x}
          y2={p2.y}
          stroke={
            isMajor
              ? "color-mix(in oklab, var(--foreground) 55%, transparent)"
              : "color-mix(in oklab, var(--foreground) 25%, transparent)"
          }
          strokeWidth={isMajor ? 1.1 : 0.8}
        />
      ))}
    </g>
  );
}
