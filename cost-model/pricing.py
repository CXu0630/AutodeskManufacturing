"""Step time and price from operation counts. No CadQuery dependency (used by training too).

Formulas recovered from FabriCAD (docs/cost-model.md); rates come from a shop profile.
Every profile uses the units in UNITS (only the currency code is free); load_shop checks this.
Other consumers may add keys; unknown keys are ignored. See docs/shop-profile.md.
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_SHOP = Path(__file__).resolve().parent.parent / "shop-profiles" / "fabricad.json"  # repo-wide default

# Standard units of a shop profile. Times (setup, clamp, fixed, per_feature, plain_hole,
# tool_change) in min; thread_per_mm in min per mm of nominal thread size; personnel_rate
# and machine_rate in currency/h; tools and max_tool (diameters) in mm; removal_rate in
# mm3/min, keyed by material and then tool diameter. usd_rate = USD per 1 unit of currency.
UNITS = {"time": "min", "cost_rate": "currency/h", "length": "mm", "removal_rate": "mm3/min"}
_PROCESS_KEYS = {
    "milling": {"personnel_rate", "personnel_on", "machine_rate", "fixed", "per_feature", "max_tool", "tools",
                "removal_rate"},
    "drilling": {"personnel_rate", "personnel_on", "machine_rate", "fixed", "plain_hole", "thread_per_mm",
                 "tool_change", "tools", "removal_rate"},
}


def load_shop(path: Path | str | None = None) -> dict:
    """Read a shop profile and check its units and keys."""
    shop = json.loads(Path(path or DEFAULT_SHOP).read_text())
    units = shop.get("units", {})
    bad = {k: units.get(k) for k, v in UNITS.items() if units.get(k) != v}
    if bad or not units.get("currency"):
        raise ValueError(f"shop profile units must be {UNITS} plus a currency code; got {units}")
    missing = [k for k in ("setup", "clamp", "usd_rate") if k not in shop]
    missing += [f"{p}.{k}" for p, keys in _PROCESS_KEYS.items() for k in sorted(keys - set(shop.get(p, {})))]
    if missing:
        raise ValueError(f"shop profile is missing {missing}")
    for p in _PROCESS_KEYS:
        if shop[p]["personnel_on"] not in ("handling", "total"):
            raise ValueError(f"{p}.personnel_on must be 'handling' or 'total'")
    return shop


def tool_size(width: float, tools: list[float], cap: float | None = None) -> float:
    """Largest standard tool no wider than the feature (smallest tool if none fits)."""
    fits = [t for t in tools if t <= width + 1e-6 and (cap is None or t <= cap)]
    return max(fits) if fits else min(tools)


def removal_rate(table: dict[str, float], tool: float) -> float:
    """mm^3/min for a tool diameter, interpolated in the shop's table."""
    pts = sorted((float(k), v) for k, v in table.items())
    if tool <= pts[0][0]:
        return pts[0][1] * tool / pts[0][0]
    for (d0, r0), (d1, r1) in zip(pts, pts[1:]):
        if tool <= d1:
            return r0 + (r1 - r0) * (tool - d0) / (d1 - d0)
    return pts[-1][1]


def step_price(process: str, n_features: int, clamps: int, feature_cut_min: float,
               shop: dict, threads_mm: list[float] = ()) -> dict:
    """Time [min] and cost (in the shop's currency) for one milling or drilling step.

    feature_cut_min: sum of volume / removal rate over the step's features.
    threads_mm: nominal sizes of threaded holes (drilling); other holes are plain.
    """
    p = shop[process]
    cut = feature_cut_min + p["fixed"]
    if process == "milling":
        cut += p["per_feature"] * n_features
    else:
        n_thr = min(len(threads_mm), n_features)
        cut += sum(list(threads_mm)[:n_thr]) * p["thread_per_mm"] + (n_features - n_thr) * p["plain_hole"]
    handling = shop["setup"] + shop["clamp"] * clamps
    time = cut + handling + p.get("tool_change", 0.0)
    personnel = p["personnel_rate"] / 60 * (handling if p["personnel_on"] == "handling" else time)
    machine = p["machine_rate"] / 60 * cut
    return {"cut_min": round(cut, 3), "time_min": round(time, 3), "cost": round(personnel + machine, 2),
            "breakdown": {"personnel": round(personnel, 2), "machine": round(machine, 2)}}
