"""cnc-dfm-review: the review step on the Anthropic API, between `cnc-dfm run` and `cnc-dfm report`.

  cnc-dfm-review [-C validator] --request R [--model claude-opus-5-5] [--effort high]

Reads runs/<id>/iter-<n>/features.json and results.json, writes review.json there (and review.log.jsonl).
Exit codes: 0 written, 1 no review (credentials, API error, refusal, no valid submission) or an invalid input.
"""

import argparse
import os
import sys
from pathlib import Path

from cnc_dfm import contracts, request

from .agent import MODEL, ReviewError, review


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="cnc-dfm-review", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-C", dest="chdir", metavar="DIR", help="run as if started in DIR, like git -C")
    p.add_argument("--request", required=True)
    p.add_argument("--model", default=MODEL)
    p.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    args = p.parse_args(argv)
    if args.chdir:
        os.chdir(args.chdir)
    try:
        req, ctx = request.load(args.request)
        out = Path("runs") / req["request_id"] / f"iter-{req['iteration']}"
        inv = contracts.load_validated(out / "features.json", "feature_inventory")
        results = contracts.load_validated(out / "results.json", "rule_results")
        doc = review(req, ctx, inv, results, model=args.model, effort=args.effort, log=out / "review.log.jsonl")
    except (ReviewError, contracts.ContractError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    print(contracts.write(doc, out / "review.json", "review"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
