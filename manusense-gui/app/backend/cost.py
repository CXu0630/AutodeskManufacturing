"""Price from the team cost model (cost-model/predict.py, rule estimator), as a shop quote.

The process times and placeholder quote rates come from shops/fabricad.yaml (docs/shop-profile.md, "Shop quote").
The Machinist screen can override the machine rate, the labour rate and each material's stock price; those are the
rates a real shop sets. The quote's tooling (which end mills and drills, their reach) is the checking shop's: the
Custom form's tool table and drill sizes, or the chosen shops/*.yaml profile's tools. The price shown is quote.per_piece at the brief's quantity: programming and setup per job,
machining, loading, deburring and stock per piece.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "cost-model"))   # hyphenated folder, not a package

from predict import add_usd, predict               # noqa: E402
from pricing import MATERIAL_TAGS, load_shop, quote_material  # noqa: E402

from .shop import end_mills  # noqa: E402

SHOP = load_shop()   # shops/fabricad.yaml, schema-checked
USD = SHOP["costing"]["usd_rate"]
MATERIALS = ["Aluminum 6061", "Aluminum 7075", "Steel 1018", "Stainless 304", "Delrin (POM)"]   # the UI's choices

_cache: dict[tuple, dict] = {}


def _alias(material: str) -> str | None:
    """A cost-model material alias for a UI name ('Aluminum 6061' -> 'aluminum'), or None."""
    return next((w for w in re.findall(r"[a-z_]+", material.lower()) if w in MATERIAL_TAGS), None)


def defaults() -> dict:
    """The profile's rates in USD, for the Machinist screen's placeholders."""
    q = SHOP["costing"]["quote"]
    stock = {}
    for name in MATERIALS:
        try:
            stock[name] = round(quote_material(SHOP, _alias(name) or name)[1]["price_per_kg"] * USD, 2)
        except ValueError:
            pass
    return {"machine_rate_usd_hr": round(SHOP["costing"]["milling"]["machine_rate_per_h"] * USD, 2),
            "labour_rate_usd_hr": round(q["labour_rate_per_h"] * USD, 2), "stock_usd_kg": stock}


def shop_tools(shop_form: dict | None) -> dict | None:
    """The checking shop's tools as a profile's `tools` ({end_mills: [{diameter_mm, reach_mm}], drills_mm}), or None
    to keep the cost profile's (auto-selection: the tools aren't known before the part is checked)."""
    f = shop_form or {}
    choice = f.get("profile")
    if choice:
        path = REPO / "shops" / f"{choice}.yaml"
        if choice.startswith("auto") or not path.exists():
            return None
        import yaml
        t = yaml.safe_load(path.read_text(encoding="utf-8")).get("tools") or {}
        return {"end_mills": t.get("end_mills") or SHOP["tools"]["end_mills"], "drills_mm": t.get("drills_mm") or SHOP["tools"]["drills_mm"]}
    mills = [{"diameter_mm": t["d"], "reach_mm": t["reach"] or None} for t in end_mills(f)] if f.get("tools") else []
    drills = sorted(float(x) for x in f.get("drills_mm") or [] if float(x) > 0)
    return {"end_mills": mills or SHOP["tools"]["end_mills"], "drills_mm": drills or SHOP["tools"]["drills_mm"]}


def priced_shop(shop_form: dict | None, material: str) -> dict:
    """SHOP with the checking shop's tools and the Machinist screen's machine rate, labour rate and this material's
    stock price (USD), if set."""
    f = shop_form or {}
    shop = copy.deepcopy(SHOP)
    if (t := shop_tools(f)) is not None:
        shop["tools"] = t
    c = shop["costing"]
    if f.get("machine_rate_usd_hr"):
        for p in ("milling", "drilling"):   # drilling happens on the mill (D-61)
            c[p]["machine_rate_per_h"] = float(f["machine_rate_usd_hr"]) / USD
    if f.get("labour_rate_usd_hr"):
        c["quote"]["labour_rate_per_h"] = float(f["labour_rate_usd_hr"]) / USD
    price = (f.get("stock_usd_kg") or {}).get(material)
    if price:
        try:
            _, qm = quote_material(shop, _alias(material) or material)
            qm["price_per_kg"] = float(price) / USD
        except ValueError:
            pass
    return shop


def unit_cost(part, material: str, quantity: int = 1, shop_form: dict | None = None) -> dict:
    """Cost-model result for a built Part (geometry.Part) with a quote for `quantity`, in USD. Cached.

    Returns {"ok": True, ...predict() output with *_usd fields and "quote"} or {"ok": False, "message": ...}.
    """
    f = shop_form or {}
    rates = (f.get("machine_rate_usd_hr"), f.get("labour_rate_usd_hr"), (f.get("stock_usd_kg") or {}).get(material),
             json.dumps(shop_tools(f), sort_keys=True))
    key = (part.part_id, material, int(quantity), rates)
    if key not in _cache:
        name = _alias(material)
        if name is None:
            res = {"ok": False, "message": f"No cost data for {material} in shops/{SHOP['name']}.yaml."}
        else:
            try:
                # A copy, so pricing never changes the cached part: predict() meshes the shape, and a mesh
                # makes cq's BoundingBox() inexact (the cost model uses exact bboxes since 2cb6111).
                res = {"ok": True, **add_usd(predict(part.shape.copy(), name, model="rule",
                                                     shop=priced_shop(f, material), quantity=max(1, int(quantity))),
                                             USD), "material": material}
            except Exception as e:   # geometry the estimator can't handle: show the part without a price
                res = {"ok": False, "message": f"Cost model failed: {e}"}
        _cache[key] = res
    return _cache[key]


def summary_fields(res: dict) -> dict:
    """Map a unit_cost() result onto the UI summary (docs/frontend-requests.md §2)."""
    if not res["ok"]:
        return {"est_cost_usd": None, "cycle_min": None, "clamps": None, "tools": [], "cost": None, "quote": None}
    q = res["quote"]
    return {
        "est_cost_usd": q["per_piece_usd"],
        "cycle_min": q["times_min"]["machine_per_piece"],
        "clamps": q["clamps"],
        # the quote's tools: roughing and drills, then the small ones for corners and opening out
        "tools": [f"Ø{d:g}" for d in sorted({t[k] for t in q.get("tooling", []) for k in ("rough", "finish", "drill", "open_out") if t[k]})],
        "quote": {
            "quantity": q["quantity"], "material": res["material"], "per_piece_usd": q["per_piece_usd"],
            "job_total_usd": q["job_total_usd"], "per_job_usd": q["per_job_usd"],
            "per_piece_breakdown_usd": q["per_piece_breakdown_usd"], "times_min": q["times_min"],
            "stock_mm": q["stock_mm"], "stock_kg": q["stock_kg"],
            "excludes": q["excludes"], "not_priced": (res.get("not_priced") or []) + (q.get("not_priced") or []),
            "tooling": q.get("tooling") or [],
            "problems": q.get("problems") or [],   # what the shop's tools can't do as drawn: cards (sanity.tool_cards)
        },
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
