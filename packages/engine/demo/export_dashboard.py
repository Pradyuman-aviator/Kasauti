"""Regenerate the dashboard's records from real local engine runs.

    bun run data                       # from the repo root
    python -m demo.export_dashboard    # from packages/engine

Writes apps/kasauti/public/data/{n1,n2,s6}.json: the full N1 and N2 verdict and
repair records and the S6 scope result, exactly as `kasauti demo <name> --json`
prints them. Traffic is SIMULATED; counts are MEASURED on it. Each run has a
new run_id, so the files change on every export: commit them when the
records themselves changed.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path

from demo.scenarios_local import run_scenario
from kasauti.paths import WEB_APP

SCENARIOS = ("N1", "N2", "S6")


def export(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name in SCENARIOS:
        with contextlib.redirect_stdout(io.StringIO()):     # the scenarios narrate; the files are the output
            record = run_scenario(name)
        path = out_dir / f"{name.lower()}.json"
        path.write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m demo.export_dashboard")
    ap.add_argument("--out", type=Path, default=WEB_APP / "public" / "data")
    args = ap.parse_args(argv)
    for path in export(args.out):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
