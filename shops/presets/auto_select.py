"""Pick a machine preset and a tool-set preset for a part from its recognized features.

    python shops/presets/auto_select.py validator/runs/<request_id>/iter-1/features.json [--out shops/<shop>.yaml]

Input is the validator's feature inventory (`cnc-dfm probe`, schema feature_inventory/1).
Output is the picks, the reasons, which tool would cut each feature, the features no preset
tool can cut, and the composed shop profile (compose.py). Picks are made in file order of the
preset files, so the first preset that can do the job wins: order the files by preference.
`shop` limits the picks to one shop's presets (e.g. cmu-techspark); without it, the generic ones.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compose

PRINCIPAL = {"+X", "-X", "+Y", "-Y", "+Z", "-Z"}
DRILL_MATCH_MM = 0.01  # a hole is drilled when a drill is within this of its diameter
CORNER_RATIO = 1.3  # corner radius / tool radius the ruleset asks for (F-03)


# ------------------------------------------------------------------ machine
def _needs_multi_axis(inv: dict) -> list[str]:
    """Reasons the part can't be cut with principal-direction setups alone (empty if it can)."""
    why = []
    for f in inv["features"]:
        if f["type"] == "machined_surface":
            continue
        dirs = f["access_directions"]
        if not dirs:
            why.append(f"{f['feature_id']}: no straight-line access from any direction")
        elif not any(isinstance(d, str) and d in PRINCIPAL for d in dirs):
            why.append(f"{f['feature_id']}: reachable only from a tilted direction {dirs}")
    if (inv["part"].get("items") or {}).get("undercut"):
        why.append("part has an undercut")
    return why


def _fits(stock: list[float], envelope: list[float] | None) -> bool:
    """Stock fits the travel in some axis-aligned orientation (compares sorted sizes)."""
    return envelope is None or all(s <= e for s, e in zip(sorted(stock), sorted(envelope)))


def pick_machine(inv: dict, shop: str | None = None) -> tuple[str | None, list[str]]:
    stock = inv["part"]["stock_estimate_mm"]
    multi = _needs_multi_axis(inv)
    reasons = list(multi)
    for pid, p in compose.for_shop(compose.machines(), shop).items():
        m = p["machine"]
        if multi and m["config"] == "3-axis":
            continue
        if not _fits(stock, m.get("envelope_mm")):
            reasons.append(f"{pid}: stock {stock} mm does not fit travel {m.get('envelope_mm')} mm")
            continue
        if multi:
            reasons.append(
                f"{pid}: {m['config']} for the features above (5-axis only if they need "
                "simultaneous motion, which the probe can't tell)"
            )
        else:
            setups = inv["part"].get("derived_setups") or []
            reasons.append(
                f"{pid}: every feature is reachable along a principal axis; "
                f"{len(setups)} setup(s) {setups}, stock {stock} mm fits {m.get('envelope_mm')} mm"
            )
        return pid, reasons
    where = f"shop {shop}" if shop else "the generic presets"
    return None, reasons + [f"no machine in {where} can take this part"]


# ------------------------------------------------------------------ tools
def _mill_for(tools: dict, max_d: float, depth: float) -> dict | None:
    """Largest end mill no wider than max_d that reaches depth (largest = fastest, stiffest)."""
    ok = [
        m
        for m in tools.get("end_mills", [])
        if m["diameter_mm"] <= max_d + 1e-6 and m.get("reach_mm", float("inf")) >= depth - 1e-6
    ]
    return max(ok, key=lambda m: (m["diameter_mm"], -m.get("reach_mm", 0)), default=None)


def _plan_feature(f: dict, tools: dict) -> dict | None:
    """{need, tool, how} for one feature, tool None if the set can't cut it. None if no tool is needed."""
    p, t = f["parameters"], f["type"]
    if t == "hole" and isinstance(p.get("hole_diameter"), (int, float)):
        d, depth = p["hole_diameter"], p.get("hole_depth") or 0
        need = f"hole Ø{d} × {depth} mm"
        drill = min(tools.get("drills_mm", []), key=lambda x: abs(x - d), default=None)
        if drill is not None and abs(drill - d) <= DRILL_MATCH_MM:
            return {"need": need, "tool": f"drill Ø{drill}", "how": "drill"}
        mill = _mill_for(tools, d * 0.95, depth)  # helical interpolation needs a smaller cutter
        return {"need": need, "tool": mill and f"end mill Ø{mill['diameter_mm']}", "how": "interpolate"}
    if t == "internal_vertical_corner" and isinstance(p.get("corner_radius"), (int, float)):
        r, depth = p["corner_radius"], p.get("pocket_depth") or 0
        # Prefer a tool whose radius leaves the corner at 1.3 × tool radius (ruleset F-03), so the cutter
        # doesn't wrap the corner; fall back to any tool that fits (radius ≤ corner radius).
        mill = _mill_for(tools, 2 * r / CORNER_RATIO, depth)
        how = "mill"
        if mill is None:
            mill = _mill_for(tools, 2 * r, depth)
            how = "mill (tight: under F-03's 1.3 × clearance)" if mill else "mill"
        return {
            "need": f"corner R{r}, {depth} mm deep",
            "tool": mill and f"end mill Ø{mill['diameter_mm']}",
            "how": how,
        }
    if t in ("pocket", "slot"):
        gap = p.get("min_concave_radius_or_gap")
        width = p.get("cavity_width")
        depth = p.get("pocket_depth") or p.get("feature_depth") or 0
        max_d = 2 * gap if isinstance(gap, (int, float)) and gap > 0 else width
        if not isinstance(max_d, (int, float)):
            return None
        mill = _mill_for(tools, max_d, depth)
        return {
            "need": f"{t} tool ≤ Ø{round(max_d, 3)}, {depth} mm deep",
            "tool": mill and f"end mill Ø{mill['diameter_mm']}",
            "how": "mill",
        }
    return None


def plan_tools(inv: dict, tools: dict) -> list[dict]:
    out = []
    for f in inv["features"]:
        row = _plan_feature(f, tools)
        if row:
            out.append({"feature_id": f["feature_id"], "type": f["type"], **row})
    return out


def pick_tool_set(inv: dict, shop: str | None = None) -> tuple[str, list[dict], list[str]]:
    """The set that leaves the fewest features uncut, then interpolates the fewest holes; ties go to file order."""
    best = None
    for tid, ts in compose.for_shop(compose.tool_sets(), shop).items():
        plan = plan_tools(inv, ts["tools"])
        score = (
            sum(r["tool"] is None for r in plan),
            sum(r["how"] == "interpolate" and r["tool"] is not None for r in plan),
        )
        if best is None or score < best[2]:
            best = (tid, plan, score)
    tid, plan, (missing, _) = best
    reasons = [
        f"{tid}: cuts {len(plan) - missing} of {len(plan)} features"
        + ("" if not missing else "; no preset set cuts the rest (they are DFM issues, not a tool choice)")
    ]
    return tid, plan, reasons


# ------------------------------------------------------------------ both
def select(
    inv: dict,
    *,
    shop: str | None = None,
    name: str = "auto",
    source: str | None = None,
    base=compose.DEFAULT_BASE,
) -> dict:
    """Picks, reasons, tool plan, uncut features and the composed profile for a feature inventory."""
    machine, m_reasons = pick_machine(inv, shop)
    tool_set, plan, t_reasons = pick_tool_set(inv, shop)
    profile = None
    if machine:
        what = (
            f"shop {shop} presets (see each preset's source)"
            if shop
            else "generic presets (typical catalog values, not a real shop)"
        )
        src = source or (
            f"Auto-selected from {what} for {inv['model']['path']}; materials and costing from the base profile"
        )
        profile = compose.compose([machine], tool_set, name=name, source=src, base=base)
    return {
        "shop": shop,
        "machine": machine,
        "tool_set": tool_set,
        "reasons": m_reasons + t_reasons,
        "tool_plan": plan,
        "uncut": [r for r in plan if r["tool"] is None],
        "profile": profile,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("features", help="features.json from `cnc-dfm probe`")
    ap.add_argument("--shop", help=f"pick only from one shop's presets: {', '.join(compose.shops())}")
    ap.add_argument("--name", default="auto", help="name of the composed profile")
    ap.add_argument("--out", help="write the composed profile here (YAML)")
    ap.add_argument("--json", action="store_true", help="print the whole result as JSON")
    a = ap.parse_args(argv)
    res = select(json.loads(Path(a.features).read_text(encoding="utf-8")), shop=a.shop, name=a.name)
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"machine:  {res['machine']}\ntool set: {res['tool_set']}")
        for r in res["reasons"]:
            print(f"  - {r}")
        for r in res["tool_plan"]:
            print(f"  {r['feature_id']:<36} {r['need']:<40} → {r['tool'] or 'NO TOOL'} ({r['how']})")
    if a.out and res["profile"]:
        Path(a.out).write_text(compose.dump(res["profile"]), encoding="utf-8")
    return 0 if res["machine"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
