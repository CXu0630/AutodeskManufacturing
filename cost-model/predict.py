"""CadQuery part -> operations and price as JSON, with a switchable model.

    python predict.py part.py --material steel [--model rule|untrained|runs/x/best.pt]
                      [--counts decoded|head] [--stock 130x90x35] [--threads 10,10]
                      [--shop ../shops/fabricad.yaml] [--usd-rate 1.16] [--quote QTY] [--out result.json]

`part.py` is a CadQuery script that assigns the part to `result` or `part` (a .step file also works).
Models:
  rule        estimate.py (geometry rules), no torch needed
  untrained   OpsModel with random weights: checks the pipeline, numbers are meaningless
  PATH.pt     a checkpoint saved by train.py (best.pt / last.pt)
Prices are in the shop profile's currency (`cost`, `total_cost`) with USD alongside, at the
profile's `costing.usd_rate` (USD per unit, set by hand) unless --usd-rate is given.
Learned models predict features and clamps; cutting time per process comes from the
rule estimator's geometry (volume / removal rate), as in training evaluation.
`not_priced` lists work the price leaves out (undercuts, turned parts, the floor when nothing is
recognised); `excludes` what the FabriCAD convention never prices (programming, material, ...).
--quote QTY adds a `quote` object: a shop quote for QTY parts from the profile's costing.quote
block (programming and setup per job; loading, cutting, deburring and stock per piece).
The FabriCAD-convention fields stay as they are.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

import cadquery as cq

from approach import bbox
from estimate import estimate
from pricing import (DEFAULT_SHOP, load_shop, minimum_step, model_material, quote, quote_material,
                     resolve_material, step_price)

PROCS = ("milling", "drilling")

_RUNNER = """
import sys, cadquery as cq
ns = {"__name__": "__cadquery__"}
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), ns)
r = ns.get("result", ns.get("part"))
if r is None:
    sys.exit("script must assign the part to `result` or `part`")
cq.exporters.export(r, sys.argv[2])
"""


def load_part(path: Path, timeout: int = 60) -> cq.Shape:
    """A CadQuery script (run in a subprocess, `result` exported) or a STEP file -> Shape."""
    if path.suffix.lower() in (".step", ".stp"):
        return cq.importers.importStep(str(path)).val()
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "part.step"
        r = subprocess.run([sys.executable, "-c", _RUNNER, str(path), str(out)],
                           capture_output=True, text=True, timeout=timeout)
        if r.returncode or not out.exists():
            raise RuntimeError(f"CadQuery script failed:\n{r.stderr[-2000:]}")
        return cq.importers.importStep(str(out)).val()


def box_stock(part: cq.Shape, spec: str) -> cq.Shape:
    """'LxWxH' in mm, centred on the part's bounding box."""
    l, w, h = (float(x) for x in spec.split("x"))
    c = bbox(part).center
    return cq.Solid.makeBox(l, w, h, cq.Vector(c.x - l / 2, c.y - w / 2, c.z - h / 2))


def load_model(spec: str):
    """'untrained' or a train.py checkpoint -> (OpsModel in eval mode, description)."""
    import torch

    from model import OpsModel
    if spec == "untrained":
        torch.manual_seed(0)
        return OpsModel().eval(), {"kind": "untrained", "hidden": 128, "layers": 4}
    ck = torch.load(spec, map_location="cpu", weights_only=True)
    args = ck.get("args", {})
    m = OpsModel(args.get("hidden", 128), args.get("layers", 4))
    m.load_state_dict(ck["model"])
    return m.eval(), {"kind": "checkpoint", "path": str(spec), "hidden": args.get("hidden", 128),
                      "layers": args.get("layers", 4), "trained_on": args.get("data")}


def predict(part: cq.Shape, material: str, model: str = "rule", stock: cq.Shape | None = None,
            shop: dict | None = None, threads_mm: list[float] | None = None, counts: str = "decoded",
            quantity: int | None = None) -> dict:
    """Operations and price for one part. model: 'rule', 'untrained' or a checkpoint path.
    quantity: also quote a job of this many parts (costing.quote)."""
    shop = shop or load_shop()
    threads_mm = list(threads_mm or [])
    rates_from = None
    if quantity is not None:  # a quote material may borrow another material's removal rates
        m, qm = quote_material(shop, material)
        rates_from = qm.get("rates_from")
    est = estimate(part, rates_from or material, stock, shop, threads_mm)
    cut = {p: sum(f.cut_min for f in est.features if (f.kind == "hole") == (p == "drilling")) for p in PROCS}
    if model == "rule":
        res = {"model": {"kind": "rule"}, **asdict(est)}
        ops = [{"process": s.process, "features": s.features, "clamps": s.clamps, "directions": s.directions,
                "feature_cut_min": cut[s.process],   # the FabriCAD-convention tools'
                "items": [f for f in est.features if (f.kind == "hole") == (s.process == "drilling")]}   # the quote's
               for s in est.steps if not s.minimum]
        return _with_quote(res, ops, shop, material, rates_from, est, quantity, threads_mm, stock is not None)

    import torch

    from dataset import brep_graph
    from model import collate, decode
    net, info = load_model(model)
    graph, _ = brep_graph(part)
    b = collate([{**graph, "material": model_material(resolve_material(shop, rates_from or material))}])
    with torch.no_grad():
        dec = decode(net(b), b)[0]

    if counts == "head":  # rounded Poisson rates; no per-feature directions
        n = {p: {c: int(round(dec["count_head"][f"{p}_{c}"])) for c in ("features", "clamps")} for p in PROCS}
    else:
        n = dec["counts"]
    steps = []
    for p in PROCS:
        c = n.get(p, {})
        if c.get("features", 0) > 0:
            r = step_price(p, c["features"], c["clamps"], cut[p], shop, threads_mm if p == "drilling" else ())
            steps.append({"process": p, "features": c["features"], "clamps": c["clamps"],
                          "directions": [] if counts == "head" else
                              sorted({f["direction"] for f in dec["features"] if f["process"] == p}),
                          **r})
    not_priced = [x for x in est.not_priced if not x.startswith("no machined feature")]
    if not steps:
        steps.append(minimum_step(shop))
        not_priced.append("no machined feature predicted: price is the minimum, one setup and clamp")
    assumptions = [a for a in est.assumptions if "no opening" not in a]
    assumptions.append("cutting time per process from the rule estimator's geometry")
    if info["kind"] == "untrained":
        assumptions.append("untrained model: random weights, results are meaningless")
    res = {
        "model": {**info, "counts": counts},
        "material": est.material, "stock_mm": est.stock_mm, "removed_mm3": est.removed_mm3,
        "steps": steps,
        "total_time_min": round(sum(s["time_min"] for s in steps), 2),
        "currency": est.currency,
        "total_cost": round(sum(s["cost"] for s in steps), 2),
        "features": [{"type": f["type"], "process": f["process"], "direction": f["direction"],
                      "face_ids": f["faces"]} for f in dec["features"]],
        "count_head": {k: round(v, 3) for k, v in dec["count_head"].items()},
        "rule_baseline": {"steps": {s.process: {"features": s.features, "clamps": s.clamps, "cost": s.cost}
                                    for s in est.steps}, "total_cost": est.total_cost},
        "assumptions": assumptions,
        "not_priced": not_priced,
        "excludes": est.excludes,
    }
    ops = [{"process": s["process"], "features": s["features"], "clamps": s["clamps"],
            "directions": s["directions"], "feature_cut_min": cut[s["process"]]} for s in steps if not s.get("minimum")]
    return _with_quote(res, ops, shop, material, rates_from, est, quantity, threads_mm, stock is not None)


def _with_quote(res, ops, shop, material, rates_from, est, quantity, threads_mm, stock_given) -> dict:
    if quantity is None:
        return res
    res["quote"] = quote(ops, shop, material, est.stock_mm, quantity, threads_mm, stock_given)
    if rates_from:
        res["assumptions"].append(f"{res['quote']['material']} has no removal rates: cutting time from "
                                  f"{rates_from}'s, scaled in the quote; the FabriCAD-convention price is {rates_from}'s")
    return res


def add_usd(res: dict, usd_rate: float) -> dict:
    """USD next to every cost (steps, totals, rule baseline). usd_rate: USD per unit of currency."""
    usd = lambda x: round(x * usd_rate, 2)
    if "quote" in res:
        q = res["quote"]
        q["per_piece_usd"], q["job_total_usd"] = usd(q["per_piece"]), usd(q["job_total"])
        q["per_job_usd"] = {k: usd(v) for k, v in q["per_job"].items()}
        q["per_piece_breakdown_usd"] = {k: usd(v) for k, v in q["per_piece_breakdown"].items()}
    for s in res["steps"]:
        s["cost_usd"] = usd(s["cost"])
        s["breakdown_usd"] = {k: usd(v) for k, v in s["breakdown"].items()}
    res["total_cost_usd"] = usd(res["total_cost"])
    if "rule_baseline" in res:
        res["rule_baseline"]["total_cost_usd"] = usd(res["rule_baseline"]["total_cost"])
    res["usd_rate"] = usd_rate
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", type=Path, help="CadQuery script that assigns `result` or `part`, or a STEP file")
    ap.add_argument("--material", required=True,
                    help="a shop profile material name, or an alias: steel, aluminium (matched by tag)")
    ap.add_argument("--model", default="rule", help="rule | untrained | path to a train.py checkpoint")
    ap.add_argument("--counts", choices=("decoded", "head"), default="decoded",
                    help="learned models: counts from decoded face predictions or from the count head")
    ap.add_argument("--stock", help="box stock LxWxH in mm, centred on the part (default: bounding box)")
    ap.add_argument("--threads", default="", help="nominal sizes of threaded holes, e.g. 10,10,8")
    ap.add_argument("--shop", type=Path, default=DEFAULT_SHOP)
    ap.add_argument("--usd-rate", type=float, help="USD per unit of the shop's currency (default: the profile's costing.usd_rate)")
    ap.add_argument("--quote", type=int, metavar="QTY",
                    help="also quote a job of QTY parts from the profile's costing.quote block")
    ap.add_argument("--out", type=Path, help="write the JSON here as well as to stdout")
    a = ap.parse_args(argv)
    if a.model not in ("rule", "untrained") and not Path(a.model).is_file():
        ap.error(f"--model: no checkpoint at {a.model}")
    part, shop = load_part(a.part), load_shop(a.shop)
    res = predict(part, a.material, a.model, box_stock(part, a.stock) if a.stock else None,
                  shop, [float(x) for x in a.threads.split(",") if x], a.counts, a.quote)
    res = add_usd(res, a.usd_rate or shop["costing"]["usd_rate"])
    res = {"input": str(a.part), **res}
    text = json.dumps(res, indent=2, ensure_ascii=False)
    if a.out:
        a.out.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
