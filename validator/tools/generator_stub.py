"""Test-only stand-in for the CAD generator: applies scripted parameter changes and writes the next request.

  python tools/generator_stub.py [-C validator] --request R --script S --out R_NEXT

S (YAML): {iterations: {2: {parameters: {corner_r: 1.6}}, 3: {...}}, force_locked: false}
Reads runs/<id>/iter-<n>/brief.json. Refuses to change a parameter of a locked critical feature
(brief constraints.locked_features[].model_parameters) unless force_locked is true, which golden tests use
to simulate a generator that breaks a lock. Never reads pending_user.
"""

import argparse
import copy
import os
import sys
from pathlib import Path

import yaml

from cnc_dfm import contracts


def next_request(req, brief, script):
    n = req["iteration"] + 1
    step = (script.get("iterations") or {}).get(n)
    if step is None:
        sys.exit(f"no scripted change for iteration {n}")
    locked = {p for f in brief["constraints"]["locked_features"] for p in f["model_parameters"]}
    touched = set(step.get("parameters", {})) & locked
    if touched and not script.get("force_locked"):
        sys.exit(f"refusing to change locked model parameters {sorted(touched)}")
    out = copy.deepcopy(req)
    out["iteration"] = n
    out["previous_report"] = str(
        Path("runs") / req["request_id"] / f"iter-{req['iteration']}" / "report.json"
    )
    out["model"]["parameters"] = {**(req["model"].get("parameters") or {}), **step.get("parameters", {})}
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--request", required=True)
    p.add_argument("--script", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("-C", dest="chdir", metavar="DIR", help="run as if started in DIR, like git -C")
    args = p.parse_args(argv)
    if args.chdir:
        os.chdir(args.chdir)
    req = contracts.load_validated(args.request, "validation_request")
    brief = contracts.load_validated(
        Path("runs") / req["request_id"] / f"iter-{req['iteration']}" / "brief.json", "generator_brief"
    )
    new = contracts.validate(next_request(req, brief, contracts.load(args.script)), "validation_request")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(yaml.safe_dump(new, sort_keys=False), encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()
