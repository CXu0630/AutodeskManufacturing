"""Unit cost from the team cost model (cost-model/predict.py, rule estimator).

Rates come from the shared shop profile shops/fabricad.yaml (docs/shop-profile.md),
not from the Machinist screen's dict; that moves to the YAML in a later step.
Cost is per piece with setup and clamping included; quantity isn't modelled.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "cost-model"))   # hyphenated folder, not a package

from predict import add_usd, predict  # noqa: E402
from pricing import load_shop          # noqa: E402

SHOP = load_shop()   # shops/fabricad.yaml, schema-checked
# GUI material names -> cost-model aliases. Others have no removal rates in the profile.
ALIASES = {"aluminum": "aluminium", "steel": "steel"}

_cache: dict[tuple[str, str], dict] = {}


def _alias(material: str) -> str | None:
    words = material.lower().split()
    return next((ALIASES[w] for w in words if w in ALIASES), None)


def unit_cost(part, material: str) -> dict:
    """Cost-model result for a built Part (geometry.Part), in USD. Cached by part hash and material.

    Returns {"ok": True, ...predict() output with *_usd fields} or {"ok": False, "message": ...}.
    """
    key = (part.part_id, material)
    if key not in _cache:
        alias = _alias(material)
        if alias is None:
            res = {"ok": False, "message": f"No cost rates for {material} in shops/{SHOP['name']}.yaml; "
                                           "cost is shown for aluminium and steel only."}
        else:
            try:
                # A copy: predict() leaves the shape's bounding box 0.018 mm larger, and a second call on
                # the same shape then prices that slab as an extra feature + clamp (+$2.24 on the bracket).
                res = {"ok": True, **add_usd(predict(part.shape.copy(), alias, model="rule", shop=SHOP),
                                             SHOP["costing"]["usd_rate"])}
            except Exception as e:   # geometry the estimator can't handle: show the part without a price
                res = {"ok": False, "message": f"Cost model failed: {e}"}
        _cache[key] = res
    return _cache[key]


def summary_fields(res: dict) -> dict:
    """Map a unit_cost() result onto the UI summary (docs/frontend-requests.md §2)."""
    if not res["ok"]:
        return {"est_cost_usd": None, "cycle_min": None, "clamps": None, "tools": [], "cost": None}
    return {
        "est_cost_usd": res["total_cost_usd"],
        "cycle_min": round(res["total_time_min"], 1),
        "clamps": sum(s["clamps"] for s in res["steps"]),
        "tools": [f"Ø{d:g}" for d in sorted({f["tool_mm"] for f in res["features"]})],
        "cost": {
            "currency": res["currency"], "usd_rate": res["usd_rate"], "shop": SHOP["name"],
            "steps": [{k: s[k] for k in ("process", "features", "clamps", "directions", "time_min",
                                         "cost_usd", "breakdown_usd")} for s in res["steps"]],
            # face_ids appear only with a trained checkpoint; the rule model gives centroids
            "features": [{"process": "drilling" if f["kind"] == "hole" else "milling",
                          "direction": f["primary"], "tool_mm": f["tool_mm"],
                          "centroid": f["centroid"], "face_ids": f.get("face_ids")} for f in res["features"]],
            "assumptions": res["assumptions"],
        },
    }
