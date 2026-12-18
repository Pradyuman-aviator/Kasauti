import { boxFaces, TONE_FILLS, type Tone } from "./iso-math";

interface IsoBoxProps {
  x: number;
  y: number;
  z: number;
  w: number;
  d: number;
  h: number;
  tone?: Tone;
  strokeWidth?: number;
}

export function IsoBox({ x, y, z, w, d, h, tone = "mid", strokeWidth = 1 }: IsoBoxProps) {
  const faces = boxFaces(x, y, z, w, d, h);
  const fills = TONE_FILLS[tone];
  const stroke = tone === "lit" ? "var(--background)" : "color-mix(in oklab, var(--foreground) 24%, transparent)";

  return (
    <g>
      <polygon points={faces.left} fill={fills.left} stroke={stroke} strokeWidth={strokeWidth} strokeLinejoin="round" />
      <polygon points={faces.right} fill={fills.right} stroke={stroke} strokeWidth={strokeWidth} strokeLinejoin="round" />
      <polygon points={faces.top} fill={fills.top} stroke={stroke} strokeWidth={strokeWidth} strokeLinejoin="round" />
    </g>
  );
}
