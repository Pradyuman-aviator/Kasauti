"use client";

import { useState, type CSSProperties } from "react";
import { IconRotateClockwise2 } from "@tabler/icons-react";

// A kasauti is the touchstone a jeweller streaks gold across to test it.
// The hero replays the recorded N1 run in that form: the candidate is streaked,
// 37 marks show the payments that flip to approve, it is blocked, then the
// repaired candidate is streaked clean and passes. Numbers are the recorded
// N1 outcome on simulated traffic.

const A = { path: "M64 128 C 170 100, 300 148, 404 114 S 476 106, 496 112" };
const B = { path: "M64 254 C 176 230, 296 272, 404 240 S 476 234, 496 238" };

// Points along streak A where a replayed payment flipped. Deterministic so the
// server and client render the same marks.
function bezier(t: number, p0: number, p1: number, p2: number, p3: number) {
  const u = 1 - t;
  return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3;
}
const marks = Array.from({ length: 37 }, (_, i) => {
  const t = 0.04 + ((i * 0.6180339887) % 1) * 0.92;
  const x = bezier(t, 64, 170, 300, 404);
  const y = bezier(t, 128, 100, 148, 114) + (((i * 7) % 5) - 2) * 2.2;
  return { x, y, d: t };
}).filter(({ x }) => x < 404);

const at = (ms: number) => ({ "--at": `${ms}ms` }) as CSSProperties;

export function Touchstone() {
  const [run, setRun] = useState(0);
  return (
    <figure className="touchstone">
      <div className="ts-run" key={run}>
      <div className="touchstone-slab">
        <svg viewBox="0 0 560 320" role="img" aria-labelledby="ts-title ts-desc">
          <title id="ts-title">Kasauti tests a config change like gold on a touchstone</title>
          <desc id="ts-desc">Candidate v43 is blocked: 37 of 2,000 replayed payments flip from decline to approve. The repaired candidate keeps 152 of 154 edits and passes.</desc>
          <defs>
            <filter id="ts-grain" x="0" y="0" width="100%" height="100%">
              <feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" stitchTiles="stitch" />
              <feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 .05 0" />
            </filter>
          </defs>
          <rect className="ts-stone" x="1" y="1" width="558" height="318" rx="22" />
          <rect x="1" y="1" width="558" height="318" rx="22" filter="url(#ts-grain)" />

          <text className="ts-label" x="64" y="80" style={at(0)}>Candidate v43</text>
          <text className="ts-label ts-quiet" x="64" y="98" style={at(0)}>154 edits to the risk policy</text>
          <path className="ts-streak" d={A.path} pathLength={1} style={at(300)} />
          {marks.map(({ x, y, d }, i) => (
            <circle key={i} className="ts-mark" cx={x} cy={y} r="3.2" style={at(1300 + d * 700)} />
          ))}
          <g className="ts-stamp ts-blocked" style={at(2300)} transform="translate(468 74) rotate(-8)">
            <rect x="-58" y="-20" width="116" height="40" rx="6" />
            <text x="0" y="6">Blocked</text>
          </g>

          <text className="ts-label" x="64" y="206" style={at(3000)}>Repaired candidate</text>
          <text className="ts-label ts-quiet" x="64" y="224" style={at(3000)}>2 interacting edits reverted</text>
          <path className="ts-streak" d={B.path} pathLength={1} style={at(3200)} />
          <g className="ts-stamp ts-pass" style={at(4200)} transform="translate(476 198) rotate(-5)">
            <rect x="-46" y="-20" width="92" height="40" rx="6" />
            <text x="0" y="6">Pass</text>
          </g>
        </svg>
      </div>
      <div className="ts-lines">
        <p className="ts-line" style={at(1500)}><b>37</b> of 2,000 replayed payments flip from decline to approve.</p>
        <p className="ts-line" style={at(4300)}><b>152</b> of 154 edits kept after the repair, re-verified on the same traffic.</p>
      </div>
      </div>
      <figcaption>
        <p className="ts-note">Recorded N1 run on simulated payment traffic. A <i>kasauti</i> is the touchstone jewellers streak gold across to test it.</p>
        <button type="button" className="ts-replay" onClick={() => setRun((n) => n + 1)}>
          <IconRotateClockwise2 size={15} aria-hidden /> Replay the test
        </button>
      </figcaption>
    </figure>
  );
}
