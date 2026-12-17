"""`kasauti` command line.

Local (no AWS):  kasauti demo N1|N2|N6|N7|N9|N13|N17|N18|N19|N22|S6|S10|GATE|S1|S2|S3|S7|S8|N3|N4|N5|N10|N11 [--json]
AWS (#17):       kasauti verify --env prod --profile risk-features --version 2 [--strategy ID]
                 kasauti deploy --env prod --profile risk-features --version 2 [--strategy ID]
"""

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
    for name, helptext in (("verify", "Stage 1 in AWS: replay, verdict, repair or attestation"),
                           ("deploy", "deploy through the broker (the only allowed path)")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--env", default="prod")
        p.add_argument("--profile", default="risk-features")
        p.add_argument("--version", type=int, required=True)
        p.add_argument("--strategy")
        p.add_argument("--stack", default="kasauti")
    args = ap.parse_args(argv)

    if args.cmd == "demo":
        import contextlib
        import io

        from demo.scenarios_local import run_scenario

        if args.json:
            with contextlib.redirect_stdout(io.StringIO()):
                out = run_scenario(args.scenario)
            print(json.dumps(out, indent=2, default=str))
        else:
            run_scenario(args.scenario)
        return 0
    from kasauti.aws import cli_aws

    fn = cli_aws.verify if args.cmd == "verify" else cli_aws.deploy
    out = fn(args.env, args.profile, args.version, args.strategy, args.stack)
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
