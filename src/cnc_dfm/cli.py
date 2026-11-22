"""`cnc-dfm` command line. Deterministic steps only; agent judgment lives in the review skill."""

import argparse
import sys
from pathlib import Path

from . import contracts, coverage, request


def run_dir(req: dict) -> Path:
    return Path("runs") / req["request_id"] / f"iter-{req['iteration']}"


def cmd_evaluate(args) -> int:
    from .evaluate import evaluate_request

    req, ctx = request.load(args.request)
    out = run_dir(req)
    inventory = contracts.load_validated(args.features or out / "features.json", "feature_inventory")
    path = contracts.write(evaluate_request(req, ctx, inventory), out / "results.json", "rule_results")
    print(path)
    return 0


def cmd_probe(args) -> int:
    from .geometry.probe import probe

    req, ctx = request.load(args.request)
    print(contracts.write(probe(req, ctx), run_dir(req) / "features.json", "feature_inventory"))
    return 0


def cmd_run(args) -> int:
    """probe + evaluate (the deterministic steps only)."""
    cmd_probe(args)
    args.features = None
    return cmd_evaluate(args)


def cmd_coverage(args) -> int:
    totals, problems = coverage.write(Path(args.out))
    print(", ".join(f"{k}: {v}" for k, v in sorted(totals.items())), f"→ {args.out}")
    for p in problems:
        print(f"UNACCOUNTED {p}", file=sys.stderr)
    return 1 if problems else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="cnc-dfm", description="CadQuery CNC milling DFM validator")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("evaluate", help="features.json + request → results.json")
    e.add_argument("--request", required=True)
    e.add_argument("--features", help="default: runs/<request_id>/iter-<n>/features.json")
    e.set_defaults(fn=cmd_evaluate)
    pr = sub.add_parser("probe", help="model → features.json")
    pr.add_argument("--request", required=True)
    pr.set_defaults(fn=cmd_probe)
    r = sub.add_parser("run", help="probe + evaluate")
    r.add_argument("--request", required=True)
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("coverage", help="write docs/coverage.md; exit 1 if any statement is unaccounted for")
    c.add_argument("--out", default="docs/coverage.md")
    c.set_defaults(fn=cmd_coverage)
    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except contracts.ContractError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
