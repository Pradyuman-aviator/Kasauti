"""`kasauti` command line. Local commands first; AWS commands arrive with #17."""

from __future__ import annotations

import argparse
import json
import sys


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kasauti")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="run a demo scenario locally (e.g. N1)")
    d.add_argument("scenario", nargs="?", default="N1")
    d.add_argument("--json", action="store_true", help="print the full verdict record")
    args = ap.parse_args(argv)

    if args.cmd == "demo":
        import contextlib
        import io

        from demo.scenarios_local import run_scenario

        if args.json:
            with contextlib.redirect_stdout(io.StringIO()):
                out = run_scenario(args.scenario)
        else:
            out = run_scenario(args.scenario)
        if args.json:
            print(json.dumps(out, indent=2, default=str))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
