#!/usr/bin/env node
// Run the engine's virtualenv Python with the given arguments, from packages/engine.
//   node py.mjs -m pytest            -> .venv python -m pytest
//   node py.mjs --tool cfn-lint X    -> .venv's cfn-lint X (console scripts without a __main__)
// Works the same on Windows, macOS and Linux; the exit code is passed through.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { ENGINE, venvBin, venvPython } from "./venv.mjs";

let args = process.argv.slice(2);
let exe = venvPython;
if (args[0] === "--tool") {
  exe = venvBin(args[1]);
  args = args.slice(2);
}
if (!existsSync(exe)) {
  console.error(`${exe} not found. Run \`bun run setup\` from the repository root first.`);
  process.exit(1);
}
const cwd = process.env.KASAUTI_PY_CWD || ENGINE;
const run = spawnSync(exe, args, { cwd, stdio: "inherit" });
if (run.error) {
  console.error(run.error.message);
  process.exit(1);
}
process.exit(run.status ?? 1);
