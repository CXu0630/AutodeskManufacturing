"""Validate estimate.py against FabriCAD labels.

Each sample is split into segments: runs of consecutive milling/drilling steps with no
other geometry-changing step (welding, turning, grinding) in between. For each segment
the geometry before it is the stock and the geometry after it is the part, as a
CadQuery part would be. Predicted counts and cost are compared with the labels.

    python validate.py [--threads oracle|none] [--json out.json]
"""

from __future__ import annotations

import argparse
import json
import re
import statistics as st

from approach import segments
from estimate import estimate
from fabricad import load_all

PROCS = ("milling", "drilling")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--threads", choices=("oracle", "none"), default="none",
                    help="oracle: pass the true thread sizes from the feature text")
    ap.add_argument("--json", help="write per-segment results here")
    a = ap.parse_args()

    rows = []
    for s in load_all():
        for run, before, after in segments(s):
            threads = [float(m) for stp in run for f in stp.features
                       for m in re.findall(r"M(\d+) Gewinde", f.text)] if a.threads == "oracle" else []
            est = estimate(after, s.material, stock=before, threads_mm=threads)
            pred = {p.process: p for p in est.steps}
            for stp in run:
                p = pred.get(stp.process)
                rows.append(dict(
                    sample=s.id, step=stp.nr, process=stp.process, welded=any(x.process == "welding" and x.nr < stp.nr for x in s.steps),
                    true_features=len(stp.features), pred_features=p.features if p else 0,
                    true_clamps=stp.clamps, pred_clamps=p.clamps if p else 0,
                    true_cost=round(stp.cost, 2), pred_cost=p.cost if p else 0.0,
                ))
            # predicted steps for a process absent from the run (e.g. a pocket read as a hole)
            for proc in set(pred) - {x.process for x in run}:
                p = pred[proc]
                rows.append(dict(sample=s.id, step=None, process=proc, welded=False,
                                 true_features=0, pred_features=p.features, true_clamps=0,
                                 pred_clamps=p.clamps, true_cost=0.0, pred_cost=p.cost))

    print(f"{'sample':8s} {'step':>4s} {'process':9s} {'feat t/p':>9s} {'clamp t/p':>9s} {'cost t/p EUR':>14s}")
    for r in rows:
        flag = " welded" if r["welded"] else ""
        print(f"{r['sample']:8s} {str(r['step']):>4s} {r['process']:9s} {r['true_features']:4d}/{r['pred_features']:<4d}"
              f" {r['true_clamps']:4d}/{r['pred_clamps']:<4d} {r['true_cost']:6.2f}/{r['pred_cost']:<6.2f}{flag}")

    print(f"\nthreads: {a.threads}")
    for subset, keep in (("all", lambda r: True), ("not welded", lambda r: not r["welded"])):
        for proc in PROCS:
            R = [r for r in rows if r["process"] == proc and keep(r)]
            if not R:
                continue
            fe = sum(r["true_features"] == r["pred_features"] for r in R)
            ce = sum(r["true_clamps"] == r["pred_clamps"] for r in R)
            c1 = sum(abs(r["true_clamps"] - r["pred_clamps"]) <= 1 for r in R)
            err = [abs(r["pred_cost"] - r["true_cost"]) / r["true_cost"] for r in R if r["true_cost"]]
            print(f"{subset:10s} {proc:9s} n={len(R):2d}  features exact {fe}/{len(R)}  clamps exact {ce}/{len(R)}, ±1 {c1}/{len(R)}"
                  f"  cost |err| median {st.median(err):.0%} max {max(err):.0%}" if err else "")
        tt = sum(r["true_cost"] for r in rows if keep(r)); pt = sum(r["pred_cost"] for r in rows if keep(r))
        print(f"{subset:10s} total subtractive cost: true {tt:.2f}, predicted {pt:.2f} EUR ({(pt - tt) / tt:+.1%})")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rows, f, indent=1)


if __name__ == "__main__":
    main()
