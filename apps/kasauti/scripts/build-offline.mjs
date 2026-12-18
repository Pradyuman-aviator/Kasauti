// Ship the same React form and WebCrypto checks as a single file for file:// use.
const build = await Bun.build({
  entrypoints: ["scripts/offline.jsx"],
  minify: true,
  target: "browser",
  define: { "process.env.NODE_ENV": '"production"' },
})
if (!build.success) throw new AggregateError(build.logs)
const samples = {}
for (const name of [
  "content.json",
  "envelope.json",
  "public_key.pem",
  "tampered_envelope.json",
])
  samples[name] = await Bun.file("public/verify/sample/" + name).text()
const js = await build.outputs[0].text()
const css = await Bun.file("dashboard/features/tools.css").text()
await Bun.write(
  "public/verify/offline.html",
  `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Kasauti offline verifier</title><style>body{--background:white;--foreground:black;--card:white;--border:#ddd;--secondary:#eee;--muted-foreground:#555;font:16px system-ui;max-width:1100px;margin:auto;padding:16px}*{box-sizing:border-box}button{padding:7px;cursor:pointer}${css}</style><h1>Kasauti offline verifier</h1><main></main><script>window.offlineSamples=${JSON.stringify(samples).replaceAll("<", "\\u003c")}</script><script type="module">${js.replace(/<\/script/gi, "<\\/script")}</script></html>`
)
