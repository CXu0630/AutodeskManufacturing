"""`cnc-dfm` command line. Deterministic steps only; agent judgment lives in the review skill."""

import argparse
import os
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


def cmd_report(args) -> int:
    from .report import build

    req, ctx = request.load(args.request)
    out = run_dir(req)
    inventory = contracts.load_validated(out / "features.json", "feature_inventory")
    results = contracts.load_validated(out / "results.json", "rule_results")
    review = (
        contracts.load_validated(out / "review.json", "review") if (out / "review.json").exists() else None
    )
    previous = (
        contracts.load_validated(req["previous_report"], "report") if req.get("previous_report") else None
    )
    report, brief, md = build(req, ctx, inventory, results, review, previous)
    print(contracts.write(report, out / "report.json", "report"))
    print(contracts.write(brief, out / "brief.json", "generator_brief"))
    if report["diff"]:
        print(contracts.write(report["diff"], out / "diff.json", "diff"))
    (out / "report.md").write_text(md, encoding="utf-8")
    print(out / "report.md")
    return 0


def cmd_diff(args) -> int:
    from .report.diff import diff

    prev = contracts.load_validated(args.previous, "report")
    cur = contracts.load_validated(args.current, "report")
    d = diff(prev, cur, args.grid)
    out = Path(args.out) if args.out else Path(args.current).with_name("diff.json")
    print(contracts.write(d, out, "diff"))
    return 0


def cmd_check(args) -> int:
    contracts.load_validated(args.file, args.schema)
    print(f"{args.file}: valid {args.schema}")
    return 0


def cmd_coverage(args) -> int:
    totals, problems = coverage.write(Path(args.out))
    print(", ".join(f"{k}: {v}" for k, v in sorted(totals.items())), f"→ {args.out}")
    for p in problems:
        print(f"UNACCOUNTED {p}", file=sys.stderr)
    return 1 if problems else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cnc-dfm", description="CadQuery CNC milling DFM validator")
    p.add_argument("-C", dest="chdir", metavar="DIR",
                   help="run as if started in DIR (request paths and runs/ are relative to it), like git -C")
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
    rp = sub.add_parser(
        "report", help="features + results (+ review.json) → report.json, report.md, brief.json"
    )
    rp.add_argument("--request", required=True)
    rp.set_defaults(fn=cmd_report)
    d = sub.add_parser("diff", help="two report.json → diff.json")
    d.add_argument("--previous", required=True)
    d.add_argument("--current", required=True)
    d.add_argument("--grid", type=float, default=1.0, help="fingerprint grid, mm")
    d.add_argument("--out")
    d.set_defaults(fn=cmd_diff)
    k = sub.add_parser("check", help="validate a JSON / YAML file against one of the schemas")
    k.add_argument("--schema", required=True, help="e.g. review, validation_request, generator_brief")
    k.add_argument("file")
    k.set_defaults(fn=cmd_check)
    c = sub.add_parser("coverage", help="write ../docs/coverage.md; exit 1 if any statement is unaccounted for")
    c.add_argument("--out", default="../docs/coverage.md", help="default: the repo's docs/, run from validator/")
    c.set_defaults(fn=cmd_coverage)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.chdir:
        os.chdir(args.chdir)
    try:
        return args.fn(args)
    except contracts.ContractError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
