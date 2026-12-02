"""Default machine-shop profile. The machinist edits this in the Machinist view.

The tools and travel are placeholders until the team collects real numbers from a machinist. The material isn't
here: the designer's brief names it, and the part is checked and priced in that material.
"""
import copy

DEFAULT_SHOP = {
    "name": "Shop A",
    "machine": "3-axis vertical mill",
    "axes": 3,
    "travel_mm": [762, 406, 508],    # X Y Z, a Haas VF-2 class mill
    # Shop limits: None = the ruleset's own value. Set ones become rule overrides (checks.LIMITS).
    "min_wall_mm": None,
    "min_drill_mm": None,
    "max_drill_depth_ratio": None,   # depth / diameter
    # Pricing: None = the cost model profile's rate (cost.defaults()); stock price per material in USD/kg.
    "machine_rate_usd_hr": None,
    "labour_rate_usd_hr": None,
    "stock_usd_kg": {},
    # Drill sizes the shop stocks (mm): the quote drills with these and opens out other holes; the validator checks
    # holes against them (H-01). Placeholders: whole and half millimetres from 1 to 13, plus common clearance and
    # tap-drill sizes (M3–M10).
    "drills_mm": sorted({x / 2 for x in range(2, 27)} | {3.3, 3.4, 4.2, 5.5, 6.6, 6.8, 8.5, 9.0, 10.2, 11.0}),
    "tools": [
        # tool id, type, diameter mm, max reach mm (usable cutting depth)
        ["T01", "Flat end mill", 3.0, 12.0],
        ["T02", "Flat end mill", 6.0, 24.0],
        ["T03", "Flat end mill", 10.0, 35.0],
    ],
}

TOOL_COLUMNS = ["Tool", "Type", "Ø mm", "Reach mm"]


def new_shop() -> dict:
    return copy.deepcopy(DEFAULT_SHOP)


def end_mills(shop: dict) -> list[dict]:
    out = []
    for row in shop["tools"]:
        try:
            tid, ttype, d, reach = row[0], row[1], float(row[2]), float(row[3])
        except (ValueError, TypeError, IndexError):
            continue
        if "end mill" in str(ttype).lower() and d > 0:
            out.append({"id": tid, "type": ttype, "d": d, "reach": reach})
    return sorted(out, key=lambda t: t["d"])
