// Build the share artwork after a site build. Requires the Anatomy skill.
// The lowered crossbar stops a configuration cartridge on its way to deployment.
// Base: 4 feet, 2 plates, 4 fasteners, 2 rails and 24 roller strips.
// Gate: paired sockets, uprights, caps, 4 guides, beam, piston, collar,
// 2 actuator blocks, stop bar and 8 hazard inserts. Cartridge: tray, lid,
// inset label, 6 code marks, 4 screws and a pull tab.
import { homedir } from "node:os"
import { readFileSync, writeFileSync, readdirSync } from "node:fs"
import { join } from "node:path"

const kit = process.env.ANATOMY_DIR || join(homedir(), ".agents/skills/anatomy")
const k = await import(join(kit, "kit/iso-kit.mjs"))
const base = { x: 0, y: 0, w: 238, d: 152, r: 10 }
const P = k.fitProjection(
  [
    ...k.boxCorners(base, -20, 0),
    ...k.boxCorners({ x: 79, y: 8, w: 36, d: 136 }, 0, 124),
  ],
  600,
  530,
  { pad: 18, azimuth: 48, elevation: 31 }
)
let parts = ""
function box(x, y, z, w, d, h, r = 1, style = "") {
  parts += k.solidSvg(
    k.slabOf({ x, y, w, d, r }, z, h, P, 7, Math.min(0.8, h / 4)),
    { className: style }
  )
}
function screw(x, y, z) {
  parts += k.solidSvg(k.cylinder(x, y, 2.4, z, 1, P, 16), {
    className: "steel",
  })
  parts += k.dotsSvg([k.iso([x, y, z + 1], P)], { size: 1.3 })
}
for (const [x, y] of k.corners(base, 16))
  box(x - 10, y - 10, -20, 20, 20, 8, 4, "black")
box(0, 0, -12, 238, 152, 8, 10, "steel")
box(0, 0, -4, 238, 152, 4, 10)
parts += k.lineSvg(k.planOutline(k.insetPlan(base, 4), 0, P))
for (const [x, y] of k.corners(base, 10)) screw(x, y, 0)
box(10, 28, 0, 218, 96, 3, 4, "black")
for (let x = 12; x < 228; x += 9) box(x, 33, 3, 7, 86, 3, 1, "steel")
for (const y of [27, 119]) box(10, y, 0, 218, 6, 8, 1)
function post(y) {
  box(80, y, 0, 36, 18, 9, 3, "black")
  box(84, y + 2, 9, 28, 14, 82, 2, "steel")
  for (const x of [87, 105]) box(x, y + 16, 9, 4, 1, 82, 0.4, "black")
  box(80, y, 91, 36, 18, 4, 2, "black")
}
post(9)
box(93, 27, 7, 10, 98, 19, 1, "gold")
for (let i = 0; i < 8; i++) box(103, 29 + i * 12, 7, 1, 6, 19, 0.3, "black")
box(89, 28, 26, 18, 96, 5, 1, "black")
box(92, 67, 31, 12, 18, 64, 2)
box(87, 61, 73, 22, 30, 22, 3, "steel")
box(86, 60, 71, 24, 32, 4, 2, "black")
post(125)
box(78, 8, 95, 40, 136, 14, 4)
for (const y of [16, 136]) for (const x of [85, 111]) screw(x, y, 109)
box(82, 51, 109, 32, 50, 5, 3, "black")
box(85, 54, 114, 26, 44, 10, 3, "steel")
for (let y = 60; y <= 92; y += 4) box(90, y, 124, 16, 1.5, 0.5, 0.6, "black")
box(105, 36, 6, 90, 80, 7, 4, "steel")
box(105, 36, 13, 90, 80, 6, 4, "black")
for (const x of [111, 189]) for (const y of [42, 110]) screw(x, y, 19)
box(117, 48, 19, 65, 56, 1, 3, "ink")
for (const [i, w] of [24, 36, 20, 31, 15, 28].entries())
  box(125 + (i % 3) * 4, 55 + 8 * i, 20, w, 2, 0.4, 0.65, i === 3 ? "gold" : "")
box(195, 60, 8, 8, 32, 5, 2, "black")
const media = "out/_next/static/media"
const fonts = readdirSync(media).filter(
  (f) => f.includes("-s.p.") && f.endsWith(".woff2")
)
const font = fonts.find((f) => readFileSync(join(media, f)).length > 40000)
const data = (path) => readFileSync(path).toString("base64")
const html = `<!doctype html><meta charset=utf-8><style>
${k.ISO_CSS}
@font-face{font-family:Inter;src:url(data:font/woff2;base64,${data(join(media, font))})}
body{margin:0;display:flex;align-items:center;width:1200px;height:630px;overflow:hidden;background:#f8f8f6;color:#151514;font:500 30px Inter,sans-serif}
article{margin-left:72px;z-index:1}header{display:flex;align-items:center;gap:15px;font-size:43px;font-weight:720;letter-spacing:-2px}
h1{font-size:68px;line-height:1.04;font-weight:680;letter-spacing:-4px;margin:60px 0 46px}
footer{font-size:24px;letter-spacing:-.8px;color:#50504d}
figure{position:absolute;margin:0;left:576px;top:50px;width:600px}
svg{filter:drop-shadow(0 14px 10px #17171020)}
.iso[data-theme=light]{--anatomy-weight:1.1px;--anatomy-faint:#aaa9a3}
.steel{--anatomy-top:#e4e4e2;--anatomy-shade-0:#898986;--anatomy-shade-1:#aaa9a4;--anatomy-shade-2:#bfbdba;--anatomy-shade-3:#cececc}
.black,.ink{--anatomy-top:#383837;--anatomy-shade-0:#101010;--anatomy-shade-1:#171717;--anatomy-shade-2:#242424;--anatomy-shade-3:#333;--anatomy-faint:#565654}
.ink{--anatomy-top:#171716}
.gold{--anatomy-top:#ffca46;--anatomy-shade-0:#c58200;--anatomy-shade-1:#efaa12;--anatomy-shade-2:#ffba20;--anatomy-shade-3:#ffca46;--anatomy-faint:#efaa12}
</style><article><header><img width="65" src="data:image/svg+xml;base64,${data("public/kasauti.svg")}">Kasauti</header><h1>Verify config<br>changes before<br>deployment.</h1><footer>Replay traffic. Repair changes. Ship safely.</footer></article><figure class="iso" data-theme="light"><svg class="iso-svg" viewBox="0 0 600 530">${parts}</svg></figure>`
writeFileSync(process.argv[2] || "social-card.html", html)
