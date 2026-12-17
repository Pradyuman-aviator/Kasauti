#!/usr/bin/env node
// Create packages/engine/.venv (Python >= 3.10) and install the engine with its dev and aws extras.
// Idempotent: an existing venv is reused and pip only installs what changed.
// Override the base interpreter with KASAUTI_PYTHON=/path/to/python.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { ENGINE, venvPython } from "./venv.mjs";

const MIN = [3, 10];
const CHECK = `import sys; print(int(sys.version_info[:2] >= ${JSON.stringify(MIN).replace("[", "(").replace("]", ")")}))`;

function run(cmd, args, opts = {}) {
  const r = spawnSync(cmd, args, { cwd: ENGINE, stdio: "inherit", ...opts });
  if (r.error || r.status !== 0) {
    console.error(`failed: ${cmd} ${args.join(" ")}${r.error ? ` (${r.error.message})` : ""}`);
    process.exit(r.status || 1);
  }
}

function findPython() {
  const candidates = process.env.KASAUTI_PYTHON
    ? [[process.env.KASAUTI_PYTHON]]
    : [["python3.12"], ["python3"], ["python"], ["py", "-3"]];
  for (const [cmd, ...pre] of candidates) {
    const r = spawnSync(cmd, [...pre, "-c", CHECK], { encoding: "utf8" });
    if (!r.error && r.status === 0 && r.stdout.trim() === "1") return [cmd, pre];
  }
  console.error(`No Python >= ${MIN.join(".")} found. Install one or set KASAUTI_PYTHON.`);
  process.exit(1);
}

if (!existsSync(venvPython)) {
  const [cmd, pre] = findPython();
  console.log(`creating ${ENGINE}/.venv with ${[cmd, ...pre].join(" ")}`);
  run(cmd, [...pre, "-m", "venv", ".venv"]);
}
// Old bundled pips (Python 3.10) cannot do PEP 660 editable installs from pyproject.toml alone.
run(venvPython, ["-m", "pip", "install", "--disable-pip-version-check", "-q", "--upgrade", "pip>=23"]);
run(venvPython, ["-m", "pip", "install", "--disable-pip-version-check", "-q", "-e", ".[dev,aws]"]);
console.log("engine ready:", venvPython);
