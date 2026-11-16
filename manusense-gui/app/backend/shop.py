"""Default machine-shop profile. The machinist edits this in the Machinist view.

Values are placeholders until the team collects real numbers from a machinist.
"""
import copy

DEFAULT_SHOP = {
    "name": "Shop A",
    "machine": "3-axis vertical mill",
    "axes": 3,
    "material": "Aluminum 6061",
    "min_wall_mm": 1.5,
    "min_drill_mm": 1.5,
    "max_drill_depth_ratio": 6,      # depth / diameter
    "rate_usd_hr": 85,
    "setup_usd": 45,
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
