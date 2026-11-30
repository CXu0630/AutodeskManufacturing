"""Check a part without choosing a shop first: probe → pick machine and tools → validate.

    python shops/presets/pipeline.py fixtures/golden/clean_part/request.yaml

1. Pre-select probe: the validator's probe on a plain 3-axis machine with all six principal setups and no
   shop profile (D-26), so it needs nothing from this step. A feature reachable only from a tilted direction
   shows no access here, which is what makes auto_select pick a multi-axis machine.
2. auto_select picks a machine preset and a tool set from those features (from one shop's presets with
   `shop`, e.g. cmu-techspark) and composes a shop profile.
3. The validator runs on the request with that profile and machine: probe, evaluate, report.

The request is a ValidationRequest (validation_request/1) whose paths are relative to validator/, as with
`cnc-dfm -C validator`. Its `context.shop_profile` and `context.machine` are replaced by the picks; everything
else (model, material, critical features, tolerances) is kept. Everything is written under
validator/runs/<request_id>/ (gitignored, and the only place the validator's guard hook lets agents write).
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import auto_select
import compose

from cnc_dfm import cli, contracts

VALIDATOR = compose.REPO / "validator"
PRESELECT_SUFFIX = "-preselect"


@contextlib.contextmanager
def _in_validator():
    """Run with validator/ as the working directory, as `cnc-dfm -C validator` does; restore it after."""
    old = Path.cwd()
    os.chdir(VALIDATOR)
    try:
        yield
    finally:
        os.chdir(old)


def _cnc_dfm(*args: str) -> None:
    code = cli.main(list(args))
    if code:
        raise RuntimeError(f"cnc-dfm {' '.join(args)} failed (exit {code}); see the error above")


def _write_request(req: dict, path: Path) -> Path:
    contracts.validate(req, "validation_request", str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(compose.yaml.safe_dump(req, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def preselect_request(req: dict) -> dict:
    """The request for step 1: same model and critical features, plain 3-axis machine, no shop profile."""
    pre = copy.deepcopy(req)
    pre["request_id"] = req["request_id"] + PRESELECT_SUFFIX
    pre["iteration"], pre["previous_report"] = 1, None
    pre["context"].pop("shop_profile", None)
    pre["context"]["machine"] = {"config": "3-axis"}
    return pre


def run(request: dict | str | Path, *, shop: str | None = None, report: bool = True) -> dict:
    """Pre-select probe, pick presets, validate. Returns the picks and where every output was written.

    Paths in the result are relative to validator/. `verdict` and `counts` come from report.json
    (None when report=False or when no machine fits, in which case the validator isn't run).
    """
    with _in_validator():
        req = (
            contracts.load_validated(request, "validation_request")
            if not isinstance(request, dict)
            else contracts.validate(copy.deepcopy(request), "validation_request", "request")
        )
        base = Path("runs") / req["request_id"]

        # 1. pre-select probe
        pre = preselect_request(req)
        pre_path = _write_request(pre, base / "request.preselect.yaml")
        _cnc_dfm("probe", "--request", str(pre_path))
        pre_features = Path("runs") / pre["request_id"] / "iter-1" / "features.json"
        inventory = contracts.load_validated(pre_features, "feature_inventory")

        # 2. pick machine and tools
        picked = auto_select.select(inventory, shop=shop, name=f"auto-{req['request_id']}")
        out = {k: picked[k] for k in ("shop", "machine", "tool_set", "reasons", "tool_plan", "uncut")}
        out.update(
            preselect_features=str(pre_features),
            shop_profile=None,
            request=None,
            run_dir=None,
            verdict=None,
            counts=None,
        )
        if not picked["machine"]:
            return out
        profile_path = base / "shop_profile.auto.yaml"
        profile_path.write_text(compose.dump(picked["profile"]), encoding="utf-8")

        # 3. validate with the picked profile and machine
        final = copy.deepcopy(req)
        final["context"]["shop_profile"] = str(profile_path)
        final["context"]["machine"] = {"name": picked["machine"]}
        final_path = _write_request(final, base / "request.auto.yaml")
        _cnc_dfm("run", "--request", str(final_path))
        run_dir = cli.run_dir(final)
        if report:
            _cnc_dfm("report", "--request", str(final_path))
            rep = contracts.load_validated(run_dir / "report.json", "report")
            out.update(verdict=rep["verdict"], counts=rep["counts"])
        out.update(shop_profile=str(profile_path), request=str(final_path), run_dir=str(run_dir))
        return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("request", help="ValidationRequest, path relative to validator/ (or absolute)")
    ap.add_argument("--shop", help=f"pick only from one shop's presets: {', '.join(compose.shops())}")
    ap.add_argument("--no-report", action="store_true", help="stop after probe + evaluate")
    ap.add_argument("--json", action="store_true", help="print the whole result as JSON")
    a = ap.parse_args(argv)
    req = Path(a.request)
    res = run(req if req.is_absolute() else VALIDATOR / req, shop=a.shop, report=not a.no_report)
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["machine"] else 1
    print(f"machine:  {res['machine']}\ntool set: {res['tool_set']}")
    for r in res["reasons"]:
        print(f"  - {r}")
    for r in res["uncut"]:
        print(f"  no tool: {r['feature_id']} ({r['need']})")
    if res["run_dir"]:
        print(f"verdict:  {res['verdict']}  {res['counts'] or ''}")
        print(f"outputs:  validator/{res['run_dir']}/ (profile: validator/{res['shop_profile']})")
    return 0 if res["machine"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
