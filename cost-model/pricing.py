"""Step time and price from operation counts. No CadQuery dependency (used by training too).

Formulas recovered from FabriCAD (docs/cost-model.md). Rates come from a shop profile
(schemas/shop_profile.schema.json, shared with the validator): the cost model reads its
`costing` block, `tools` and `materials`. See docs/shop-profile.md.
"""

from __future__ import annotations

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
                 "aluminium": "aluminum", "aluminum": "aluminum"}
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
