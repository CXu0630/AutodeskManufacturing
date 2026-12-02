"""Step time and price from operation counts. No CadQuery dependency (used by training too).

Formulas recovered from FabriCAD (docs/cost-model.md). Rates come from a shop profile
(schemas/shop_profile.schema.json, shared with the validator): the cost model reads its
`costing` block, `tools` and `materials`. See docs/shop-profile.md.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
try:
    from cnc_dfm import contracts
except ImportError:  # not pip-installed (e.g. the Modal images): use the repo's validator/src/
    sys.path.insert(0, str(REPO / "validator" / "src"))
    from cnc_dfm import contracts

DEFAULT_SHOP = REPO / "shops" / "fabricad.yaml"  # project-wide default

# --material aliases -> shop profile material tag (validator vocabulary, D-10)
MATERIAL_TAGS = {"steel": "mild_steel", "mild_steel": "mild_steel", "baustahl": "mild_steel",
                 "aluminium": "aluminum", "aluminum": "aluminum",
                 "stainless": "stainless_steel", "stainless_steel": "stainless_steel",
                 "delrin": "pom", "pom": "pom", "acetal": "pom"}
MODEL_MATERIAL = {"mild_steel": 0, "aluminum": 1}  # trained model's material input (FabriCAD's two)


def load_shop(path: Path | str | None = None) -> dict:
    """Read a shop profile, check it against the shared schema, and require the `costing` block."""
    path = path or DEFAULT_SHOP
    shop = contracts.load_validated(path, "shop_profile")
    if "costing" not in shop:
        raise contracts.ContractError(f"{path}: no `costing` block, which the cost model needs (docs/shop-profile.md)")
    return shop


def resolve_material(shop: dict, material: str) -> dict:
    """A shop profile material by name, else the first one tagged like the alias (steel, aluminium, ...)."""
    mats = shop.get("materials") or []
    m = next((m for m in mats if m["name"].lower() == material.lower()), None)
    tag = MATERIAL_TAGS.get(material.lower())
    m = m or next((m for m in mats if tag and tag in (m.get("tags") or [])), None)
    if m is None:
        raise ValueError(f"material {material!r} is not in the shop profile: use one of "
                         f"{[x['name'] for x in mats]} or an alias {sorted(MATERIAL_TAGS)}")
    return m


def model_material(m: dict) -> int:
    """Material index for the trained model, from the profile material's tags."""
    for tag in m.get("tags") or []:
        if tag in MODEL_MATERIAL:
            return MODEL_MATERIAL[tag]
    raise ValueError(f"the trained model knows only {sorted(MODEL_MATERIAL)} (by tag); {m['name']!r} has neither")


def tools(shop: dict, process: str) -> list[float]:
    """Tool diameters [mm]: end mills for milling, drills for drilling."""
    t = shop.get("tools") or {}
    out = [e["diameter_mm"] for e in t.get("end_mills", [])] if process == "milling" else list(t.get("drills_mm", []))
    if not out:
        raise ValueError(f"shop profile has no {'tools.end_mills' if process == 'milling' else 'tools.drills_mm'}")
    return sorted(out)


def removal_table(shop: dict, process: str, material: str) -> list[list[float]]:
    """[diameter mm, mm3/min] pairs for a profile material name."""
    row = next((r for r in shop["costing"]["removal_rates_mm3_min"] if r["material"] == material), {})
    if process not in row:
        raise ValueError(f"shop profile has no costing.removal_rates_mm3_min {process} table for {material!r}")
    return row[process]


def tool_size(width: float, tools: list[float], cap: float | None = None) -> float:
    """Largest standard tool no wider than the feature (smallest tool if none fits)."""
    fits = [t for t in tools if t <= width + 1e-6 and (cap is None or t <= cap)]
    return max(fits) if fits else min(tools)


def removal_rate(table: list[list[float]], tool: float) -> float:
    """mm^3/min for a tool diameter, interpolated in the shop's table."""
    pts = sorted((float(d), float(r)) for d, r in table)
    if tool <= pts[0][0]:
        return pts[0][1] * tool / pts[0][0]
    for (d0, r0), (d1, r1) in zip(pts, pts[1:]):
        if tool <= d1:
            return r0 + (r1 - r0) * (tool - d0) / (d1 - d0)
    return pts[-1][1]


def step_price(process: str, n_features: int, clamps: int, feature_cut_min: float,
               shop: dict, threads_mm: list[float] = ()) -> dict:
    """Time [min] and cost (in costing.currency) for one milling or drilling step.

    feature_cut_min: sum of volume / removal rate over the step's features.
    threads_mm: nominal sizes of threaded holes (drilling); other holes are plain.
    """
    c = shop["costing"]
    p = c[process]
    cut = feature_cut_min + p["fixed_min"]
    if process == "milling":
        cut += p["per_feature_min"] * n_features
    else:
        n_thr = min(len(threads_mm), n_features)
        cut += sum(list(threads_mm)[:n_thr]) * p["thread_min_per_mm"] + (n_features - n_thr) * p["plain_hole_min"]
    handling = c["setup_min"] + c["clamp_min"] * clamps
    time = cut + handling + p.get("tool_change_min", 0.0)
    personnel = p["personnel_rate_per_h"] / 60 * (handling if p["personnel_on"] == "handling" else time)
    machine = p["machine_rate_per_h"] / 60 * cut
    return {"cut_min": round(cut, 3), "time_min": round(time, 3), "cost": round(personnel + machine, 2),
            "breakdown": {"personnel": round(personnel, 2), "machine": round(machine, 2)}}


# What a FabriCAD-convention price leaves out; reported with every result so it isn't read as a quote.
EXCLUDES = ["programming", "stock material", "deburring and finishing", "special tooling",
            "quantity (price is per piece; setup is not spread over a batch)"]


def minimum_step(shop: dict) -> dict:
    """The floor when no feature is recognised: one milling setup and clamp, no cutting
    (facing the stock is the least any machined part needs)."""
    return {"process": "milling", "features": 0, "clamps": 1, "directions": ["+z"], "minimum": True,
            **step_price("milling", 0, 1, 0.0, shop)}


QUOTE_EXCLUDES = ["special tooling (T-slot, long-reach, form cutters)", "tolerances tighter than the shop's standard, "
                  "inspection reports", "finishing (anodising, plating, heat treatment)", "shipping", "margin"]


def quote_material(shop: dict, material: str) -> tuple[dict, dict]:
    """(profile material, its costing.quote.materials entry) for a name or alias."""
    m = resolve_material(shop, material)
    q = shop["costing"].get("quote")
    if q is None:
        raise ValueError("shop profile has no costing.quote block, which quote mode needs (docs/shop-profile.md)")
    qm = next((x for x in q["materials"] if x["material"] == m["name"]), None)
    if qm is None:
        raise ValueError(f"no costing.quote.materials entry for {m['name']!r}")
    return m, qm


# Shop-quote tooling (C5): which of the shop's tools cut each feature, and how long the small-tool work takes. The
# FabriCAD-convention price keeps its own rule (largest tool that fits the feature, estimate.py).
FINISH_FEED_MM_MIN = 600.0   # default wall feed of a Ø6 end mill, mm/min (costing.quote.materials[].finish_feed_mm_min)
OPEN_OUT_MM = 0.05           # a hole this much bigger than the shop's nearest drill is opened out with an end mill
TOOL_CHANGE_MIN = 0.3        # each extra tool a feature needs (corner finishing, opening out)


def _end_mills(shop: dict) -> list[dict]:
    """[{"d", "reach"}] from tools.end_mills, smallest first; reach None = not limited."""
    return sorted(({"d": float(e["diameter_mm"]), "reach": e.get("reach_mm")} for e in (shop.get("tools") or {}).get("end_mills", [])),
                  key=lambda t: t["d"])


def _pick(mills: list[dict], width: float, depth: float, cap: float | None = None) -> tuple[dict | None, bool]:
    """(largest end mill no wider than `width` that reaches `depth`, reaches). Without one that reaches: the longest
    that fits, and False. (None, False) if none fits."""
    fits = [t for t in mills if t["d"] <= width + 1e-6 and (cap is None or t["d"] <= cap)]
    if not fits:
        return None, False
    reach = [t for t in fits if t["reach"] is None or t["reach"] >= depth - 1e-6]
    if reach:
        return reach[-1], True
    return max(fits, key=lambda t: (t["reach"], t["d"])), False


def _finish_min(d: float, depth: float, path_mm: float, feed6: float) -> float:
    """Minutes for a small-tool pass along `path_mm`, in axial steps of half the tool's diameter, at a feed that
    scales with the diameter (feed6 for a Ø6)."""
    ap = max(0.5 * d, 0.2)
    feed = feed6 * min(d, 12.0) / 6.0
    return math.ceil(max(depth, ap) / ap - 1e-9) * path_mm / feed


def quote_tooling(items: list, shop: dict, process: str, table: list, speed: float, feed6: float) -> dict:
    """Tooling and cutting minutes per feature of one process, with the shop's own tools (tools.end_mills with
    reach_mm, tools.drills_mm). items: estimate.Feature (or dicts with the same keys).

    Milling: roughing with the largest end mill that fits the opening and reaches the depth, at the shop's removal
    rate for it; inside corners tighter than that tool's radius get a finishing pass with the largest end mill that
    fits them (the path model in _finish_min). Drilling: the shop's drill of the hole's size, else the nearest
    smaller one plus opening out with an end mill (helical) when the gap is over OPEN_OUT_MM.
    Returns {"cut_min", "features": [{at, kind, rough, finish, drill, open_out, minutes}], "not_priced": [...],
    "problems": [{kind, at, text, ...}]}: what the shop's tools can't do as drawn (reach, opening, hole, corner).
    """
    g = lambda f, k: f[k] if isinstance(f, dict) else getattr(f, k)  # noqa: E731
    mills = _end_mills(shop)
    cap = shop["costing"]["milling"].get("max_tool_mm")
    out, notes, problems, total = [], [], [], 0.0
    for f in items:
        at = [round(x, 1) + 0.0 for x in g(f, "centroid")]   # + 0.0: no "-0.0" in messages
        vol, depth = g(f, "volume_mm3"), g(f, "depth_mm")
        row = {"at": at, "kind": g(f, "kind"), "rough": None, "finish": None, "drill": None, "open_out": None}
        if process == "milling":
            opening = g(f, "opening_mm") or g(f, "width_mm")
            t, reaches = _pick(mills, opening, depth, cap)
            if t is None:
                t = mills[0]
                notes.append(f"opening {opening:g} mm at {tuple(at)} is narrower than the shop's smallest end mill "
                             f"(Ø{t['d']:g}): not priced")
                problems.append({"kind": "opening", "at": at, "opening_mm": opening, "tool_mm": t["d"], "text": notes[-1]})
            elif not reaches:
                notes.append(f"no end mill in the shop reaches {depth:g} mm deep through {opening:g} mm at {tuple(at)} "
                             f"(longest that fits: Ø{t['d']:g} × {t['reach']:g} mm): long-reach tooling or EDM, not priced")
                problems.append({"kind": "reach", "at": at, "depth_mm": depth, "opening_mm": opening, "tool_mm": t["d"],
                                 "reach_mm": t["reach"], "text": notes[-1]})
            minutes = vol / (removal_rate(table, t["d"]) * speed)
            row["rough"] = t["d"]
            tight = [r for r in g(f, "corners_mm") if r < t["d"] / 2 - 1e-6]
            small = mills[0]["d"] / 2
            if any(0 < r < small - 1e-6 for r in tight):   # sharp (0) corners are the checker's F-01, not repeated here
                r = min(x for x in tight if x > 0)
                problems.append({"kind": "corner", "at": at, "radius_mm": r, "tool_mm": mills[0]["d"],
                                 "text": f"inside corners of R{r:g} mm at {tuple(at)} are tighter than the shop's smallest "
                                         f"end mill (Ø{mills[0]['d']:g}, R{small:g}): it leaves R{small:g}"})
            if tight:
                ft, _ = _pick(mills, max(2 * min(tight), mills[0]["d"]), depth)
                ft = ft or mills[0]
                # per corner: round the corner the roughing tool left, plus a lead-in and lead-out
                path = len(tight) * (math.pi / 2 * t["d"] / 2 + 2 * ft["d"])
                minutes += _finish_min(ft["d"], depth, path, feed6) + TOOL_CHANGE_MIN
                row["finish"] = ft["d"]
        else:
            bore = g(f, "width_mm")
            drills = sorted(float(x) for x in (shop.get("tools") or {}).get("drills_mm", []))
            exact = [x for x in drills if abs(x - bore) <= 0.05]
            under = [x for x in drills if x < bore]
            d = exact[0] if exact else max(under) if under else None
            minutes = 0.0
            if d is not None:
                minutes = vol / (removal_rate(table, d) * speed)
                row["drill"] = d
            if d is None or bore - d > OPEN_OUT_MM:
                t, _ = _pick(mills, bore - 1e-3, depth)   # an end mill smaller than the hole, to circle it
                if t is None and d is None:
                    notes.append(f"no drill or end mill in the shop makes the Ø{bore:g} hole at {tuple(at)}: not priced")
                    problems.append({"kind": "hole", "at": at, "bore_mm": bore, "text": notes[-1]})
                elif t is not None:
                    # helical: the end mill circles the hole, half its diameter down per turn
                    minutes += _finish_min(t["d"], depth, math.pi * max(bore - t["d"], 0.1), feed6) + TOOL_CHANGE_MIN
                    row["open_out"] = t["d"]
        row["minutes"] = round(minutes, 3)
        total += minutes
        out.append(row)
    return {"cut_min": total, "features": out, "not_priced": notes, "problems": problems}


def quote(steps: list[dict], shop: dict, material: str, stock_mm: list[float], quantity: int = 1,
          threads_mm: list[float] = (), stock_given: bool = False) -> dict:
    """A shop quote for a job of `quantity` parts, from per-process operations.

    steps: [{process, features, clamps, directions (may be empty), feature_cut_min}], where
    feature_cut_min is the sum of volume / removal rate at the profile's rates (as in step_price).
    Programming and setup are per job; loading, cutting, deburring and stock are per piece.
    """
    if quantity < 1:
        raise ValueError("quantity must be at least 1")
    c = shop["costing"]
    q = c["quote"]
    m, qm = quote_material(shop, material)
    speed = qm.get("removal_rate_factor", 1.0)
    drill_on_mill = q.get("drill_on_mill", False)

    n_feat = sum(s["features"] for s in steps)
    dirs = [set(s.get("directions") or []) for s in steps]
    if drill_on_mill and all(d or not s["features"] for d, s in zip(dirs, steps)):
        clamps = len(set().union(*dirs)) if dirs else 0
    else:
        clamps = sum(s["clamps"] for s in steps)
    clamps = max(clamps, 1)  # even a plain block is faced once

    machine_cost, cut_total = 0.0, 0.0
    tooling, tool_notes, tool_problems = [], [], []
    feed6 = qm.get("finish_feed_mm_min", FINISH_FEED_MM_MIN)
    for s in steps:
        p = c[s["process"]]
        if s.get("items") is not None:   # the shop's own tools, per feature (quote_tooling)
            qt = quote_tooling(s["items"], shop, s["process"], removal_table(shop, s["process"], qm.get("rates_from") or m["name"]),
                               speed, feed6)
            tooling += qt["features"]
            tool_notes += qt["not_priced"]
            tool_problems += qt["problems"]
            cut = qt["cut_min"] + p["fixed_min"]
        else:
            cut = s["feature_cut_min"] / speed + p["fixed_min"]
        if s["process"] == "milling":
            cut += p["per_feature_min"] * s["features"]
        else:
            n_thr = min(len(threads_mm), s["features"])
            cut += (sum(list(threads_mm)[:n_thr]) * p["thread_min_per_mm"]
                    + (s["features"] - n_thr) * p["plain_hole_min"] + p.get("tool_change_min", 0.0))
        rate = c["milling" if drill_on_mill else s["process"]]["machine_rate_per_h"]
        machine_cost += rate / 60 * cut
        cut_total += cut
    if not steps:  # facing only
        cut_total = c["milling"]["fixed_min"]
        machine_cost = c["milling"]["machine_rate_per_h"] / 60 * cut_total

    lab = q["labour_rate_per_h"] / 60
    programming_min = q["programming_min"] + q["programming_min_per_feature"] * n_feat
    setup_min = q["setup_min_per_clamp"] * clamps
    load_min = q["load_min_per_clamp"] * clamps
    deburr_min = q["deburr_min"] + q["deburr_min_per_feature"] * n_feat
    a = 0.0 if stock_given else 2 * q.get("stock_allowance_mm", 0.0)
    stock_dims = [round(x + a, 2) for x in stock_mm]
    kg = stock_dims[0] * stock_dims[1] * stock_dims[2] / 1e6 * qm["density_g_cm3"]
    material_cost = max(kg * qm["price_per_kg"], q.get("material_min", 0.0))

    job = {"programming": lab * programming_min, "setup": lab * setup_min}
    piece = {"machining": machine_cost, "loading": lab * load_min, "deburring": lab * deburr_min,
             "material": material_cost}
    per_piece = sum(job.values()) / quantity + sum(piece.values())
    r2 = lambda d: {k: round(v, 2) for k, v in d.items()}
    return {
        "quantity": quantity, "material": m["name"], "currency": c["currency"],
        "per_piece": round(per_piece, 2), "job_total": round(per_piece * quantity, 2),
        "per_job": r2(job), "per_piece_breakdown": r2(piece),
        "clamps": clamps, "drill_on_mill": drill_on_mill,
        "times_min": {"programming": round(programming_min, 1), "setup": round(setup_min, 1),
                      "machine_per_piece": round(cut_total, 2), "loading_per_piece": round(load_min, 1),
                      "deburring_per_piece": round(deburr_min, 1)},
        "stock_mm": stock_dims, "stock_kg": round(kg, 3),
        "excludes": QUOTE_EXCLUDES,
        # with per-feature items (the rule estimator): the shop's tools per feature, and what they can't do
        "tooling": tooling, "not_priced": tool_notes, "problems": tool_problems,
    }
