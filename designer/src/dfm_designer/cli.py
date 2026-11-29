"""dfm-designer: answer one validator brief with a proposal and the next ValidationRequest.

  dfm-designer propose --request R --out NEXT.yaml [--proposal P.json] [--proposer openai|claude|none] [-C validator]

Paths in the request (model, runs/) are relative to the validator's working directory, so run with -C validator
from the repo root, as with cnc-dfm. A code edit is written to runs/<id>/iter-<n+1>/model.py and the next request
points at it. Exit codes: 0 written, 1 guard rejected the proposal or an input is invalid, 2 nothing to do.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from cnc_dfm import contracts

from . import guard, proposer
from . import request as req_io
from .brief import brief_path, load_brief, work_list
from .model import current_parameters


def propose(args) -> int:
    request = contracts.load_validated(args.request, "validation_request")
    brief = load_brief(args.brief or brief_path(request, Path("runs")))
    work = work_list(brief)
    if not work.actionable:
        print(f"brief status is {work.status}; nothing for the designer to do", file=sys.stderr)
        return 2
    model = request["model"]
    params = current_parameters(request, Path("."))
    source = Path(model["path"]).read_text(encoding="utf-8")
    kwargs = {}
    if args.proposer in proposer.LLM:
        notes = Path(args.notes[1:]).read_text(encoding="utf-8") if (args.notes or "").startswith("@") else args.notes
        log_dir = args.log_dir or brief_path(request, Path("runs")).parent / "designer"
        kwargs = {"brief": brief, "notes": notes, "log_dir": log_dir, "model": args.model,
                  "effort": args.effort, "max_turns": args.max_turns}
    try:
        prop = proposer.PROPOSERS[args.proposer](**kwargs).propose(request, work, params, source)
    except RuntimeError as err:  # agent.ProposerError, which also wraps provider API errors
        print(f"proposer failed: {err}", file=sys.stderr)
        return 1
    try:
        guard.check(prop, work, params, source, model["entrypoint"])
    except guard.GuardError as err:
        print(err, file=sys.stderr)
        return 1
    if args.proposal:
        Path(args.proposal).parent.mkdir(parents=True, exist_ok=True)
        Path(args.proposal).write_text(
            json.dumps(prop.to_dict(source, model["path"]), indent=2) + "\n", encoding="utf-8"
        )
    if prop.empty:
        print("proposal has no changes; no request written", file=sys.stderr)
        return 2
    nxt, new_source = req_io.next_request(request, prop)
    req_io.write(nxt, new_source, Path(args.out))
    print(args.out)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="dfm-designer", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-C", dest="chdir", metavar="DIR", help="run as if started in DIR, like git -C")
    sub = p.add_subparsers(dest="command", required=True)
    pp = sub.add_parser("propose", help="answer the brief for this request's iteration")
    pp.add_argument("--request", required=True)
    pp.add_argument("--brief", help="default: runs/<request_id>/iter-<n>/brief.json")
    pp.add_argument("--out", required=True, help="next ValidationRequest (YAML)")
    pp.add_argument("--proposal", help="write the proposal JSON here")
    pp.add_argument("--proposer", choices=sorted(proposer.PROPOSERS), default="openai")
    pp.add_argument("--notes", help="designer's intent and priorities as text, or @file")
    pp.add_argument("--model", help="default: gpt-5 (openai) or claude-opus-5-5 (claude)")
    pp.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    pp.add_argument("--max-turns", type=int, default=40)
    pp.add_argument("--log-dir", help="default: runs/<id>/iter-<n>/designer (log.jsonl and every image shown)")
    args = p.parse_args(argv)
    if args.chdir:
        os.chdir(args.chdir)
    try:
        return propose(args)
    except (contracts.ContractError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
