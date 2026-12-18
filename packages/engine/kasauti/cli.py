"""`kasauti` command line.

Local (no AWS):  kasauti demo N1|N2|N6|N7|N9|N13|N17|N18|N19|N22|S6|S10|GATE|S1|S2|S3|S7|S8|N3|N4|N5|N10|N11 [--json]
AWS (#17):       kasauti verify --env prod --profile risk-features --version 2 [--strategy ID]
                 kasauti deploy --env prod --profile risk-features --version 2 [--strategy ID]
Bedrock:         kasauti draft-rules N1 [--blind] [--notes TEXT] [--model ID] [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any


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
    r = sub.add_parser("draft-rules", help="draft contract invariants with Claude on Bedrock, checked by replay")
    r.add_argument("scenario", nargs="?", default="N1", help="its baseline is known-good, its candidate known-bad")
    r.add_argument("--model", help="Bedrock model id (default: $KASAUTI_EXPLAIN_MODEL)")
    r.add_argument("--notes", help="what the reviewer wants rules about")
    r.add_argument("--blind", action="store_true", help="hide the contract's own invariants from the model")
    r.add_argument("--requests", type=int, default=600)
    r.add_argument("--json", action="store_true")
    review_cmd = sub.add_parser("review", help="Review a local verification JSON file with Bedrock")
    review_cmd.add_argument("run")
    review_cmd.add_argument("--model", help="Bedrock model ID (default: $KASAUTI_REVIEW_MODEL)")
    review_cmd.add_argument("--explain", action="store_true", help="Also request a summary using the same model")
    review_cmd.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "review":
        from pathlib import Path

        from kasauti.review.llm import apply_review, review
        from kasauti.verify.engine import ORDER

        try:
            data = json.loads(Path(args.run).read_text(encoding="utf-8"))
            record = data.get("verify", data)
            if record.get("verdict") not in ORDER:
                ap.error("Expected a verification record with an engine verdict")
            result = review(record, model=args.model)
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            ap.error(f"Invalid verification file: {exc}")
        engine = record["verdict"]
        final = apply_review(engine, result)
        output = {"run_id": record.get("run_id"), "engine_verdict": engine, "final_verdict": final, "review": result}
        if args.explain and result["model"]:
            from kasauti.explain.llm import explain

            output["explanation"] = explain({**record, "engine_verdict": engine, "verdict": final,
                                             "review": result}, model=result["model"])
        if args.json:
            print(json.dumps(output, indent=2))
        else:
            print(f"{result['label']} ({result['status']}) | {engine} -> {final}")
            print(result.get("decision") or result.get("reason"))
            for step in result.get("steps", []):
                print(step["topic"], step["text"], ", ".join(step["cites"]))
            for concern in result.get("concerns", []):
                print(concern["field"], concern["why"])
            if "explanation" in output:
                print(json.dumps(output["explanation"], indent=2))
        return 0 if result["status"] == "ok" else 2

    if args.cmd == "draft-rules":
        from demo.scenarios_local import VERIFY_SCENARIOS
        from kasauti.rules.drafter import bench_from_input, draft, render

        if args.scenario not in VERIFY_SCENARIOS:
            ap.error(f"draft-rules scenarios: {', '.join(VERIFY_SCENARIOS)}")
        factory: Any = VERIFY_SCENARIOS[args.scenario][1]   # each takes n (request count)
        inp = factory(n=args.requests)
        out = draft(bench_from_input(inp, blind=args.blind), model=args.model, notes=args.notes)
        print(json.dumps(out, indent=2, default=str) if args.json else render(out))
        return 0 if out["status"] in ("ok", "disabled") else 2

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
