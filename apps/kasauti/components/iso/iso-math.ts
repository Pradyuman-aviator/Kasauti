export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export interface Point2D {
  x: number;
  y: number;
}

const COS30 = Math.cos(Math.PI / 6);
const SIN30 = Math.sin(Math.PI / 6);

/** Project world (x, y, z) into 2D SVG coordinates around (ox, oy). */
export function iso(x: number, y: number, z = 0, ox = 410, oy = 115): Point2D {
  return {
    x: Number((ox + (x - y) * COS30).toFixed(2)),
    y: Number((oy + (x + y) * SIN30 - z).toFixed(2)),
  };
}

export function pts(points: Point2D[]): string {
  return points.map((p) => `${p.x},${p.y}`).join(" ");
}

export type Tone = "lo" | "mid" | "hi" | "lit";

export interface BoxFaces {
  top: string;
  left: string;
  right: string;
  outline: string;
}

/** Compute polygon point strings for an axis-aligned 3D box [x..x+w, y..y+d, z..z+h]. */
export function boxFaces(x: number, y: number, z: number, w: number, d: number, h: number, ox = 410, oy = 115): BoxFaces {
  const p001 = iso(x, y, z + h, ox, oy);
  const p101 = iso(x + w, y, z + h, ox, oy);
  const p111 = iso(x + w, y + d, z + h, ox, oy);
  const p011 = iso(x, y + d, z + h, ox, oy);

  const p100 = iso(x + w, y, z, ox, oy);
  const p110 = iso(x + w, y + d, z, ox, oy);
  const p010 = iso(x, y + d, z, ox, oy);

  return {
    top: pts([p001, p101, p111, p011]),
    left: pts([p011, p111, p110, p010]),
    right: pts([p101, p111, p110, p100]),
    outline: pts([p001, p101, p100, p110, p010, p011]),
  };
}

/** Four-tone shading fills using CSS variables so light/dark themes stay strictly black & white with crisp contrast. */
export const TONE_FILLS: Record<Tone, { top: string; left: string; right: string }> = {
  lo: {
    top: "color-mix(in oklab, var(--foreground) 12%, var(--card))",
    left: "color-mix(in oklab, var(--foreground) 7%, var(--card))",
    right: "color-mix(in oklab, var(--foreground) 17%, var(--card))",
  },
  mid: {
    top: "color-mix(in oklab, var(--foreground) 20%, var(--card))",
    left: "color-mix(in oklab, var(--foreground) 13%, var(--card))",
    right: "color-mix(in oklab, var(--foreground) 27%, var(--card))",
  },
  hi: {
    top: "color-mix(in oklab, var(--foreground) 30%, var(--card))",
    left: "color-mix(in oklab, var(--foreground) 21%, var(--card))",
    right: "color-mix(in oklab, var(--foreground) 39%, var(--card))",
  },
  lit: {
    top: "var(--foreground)",
    left: "color-mix(in oklab, var(--foreground) 82%, var(--background))",
    right: "color-mix(in oklab, var(--foreground) 68%, var(--background))",
  },
};
