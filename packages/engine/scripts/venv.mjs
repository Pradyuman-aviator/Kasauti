// Location of the engine's virtualenv, shared by py.mjs and setup.mjs.
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const ENGINE = join(dirname(fileURLToPath(import.meta.url)), "..");
const BIN = process.platform === "win32" ? "Scripts" : "bin";
const EXE = process.platform === "win32" ? ".exe" : "";

export const venvBin = (name) => join(ENGINE, ".venv", BIN, `${name}${EXE}`);
export const venvPython = venvBin("python");
