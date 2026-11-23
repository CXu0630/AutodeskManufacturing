"""Stub analyzer. Returns the issue-report JSON the UI is built against.

It runs the real CadQuery geometry and finds the real faces, but the checks are
simple rules over the sample parts' parameters. The validator replaces the
checks later; the JSON shape stays the same. Cost is real (backend/cost.py).
"""
from __future__ import annotations

import ast
import math
import re

from . import cost
from . import geometry as geo
from .intent import conflicts_for
from .shop import end_mills

LOCK_GROUPS = {
    "Overall size": {"L", "W", "H", "T"},
    "Pocket depth": {"DEPTH"},
    "Hole sizes": {"PIN_D", "BORE_D", "SIDE_HOLE_D"},
    "Side features": {"SIDE_HOLE"},
}
LOCK_OPTIONS = list(LOCK_GROUPS)


# ---------------------------------------------------------------- parameters
def read_params(code: str) -> dict:
    """Top-level UPPERCASE constants, e.g. CORNER_R = 0.5 or L, W, H = 80, 50, 20."""
    params = {}
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return params
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        tgt = node.targets[0]
        try:
            val = ast.literal_eval(node.value)
        except (ValueError, SyntaxError):
            continue
        if isinstance(tgt, ast.Name) and tgt.id.isupper():
            params[tgt.id] = val
        elif isinstance(tgt, ast.Tuple) and isinstance(val, tuple) and len(tgt.elts) == len(val):
            for e, v in zip(tgt.elts, val):
                if isinstance(e, ast.Name) and e.id.isupper():
                    params[e.id] = v
    return params


def sample_kind(code: str) -> str | None:
    m = re.search(r"#\s*sample:\s*(\w+)", code)
    return m.group(1) if m else None


def param_line(code: str, name: str) -> int | None:
    for i, line in enumerate(code.splitlines(), 1):
        if re.match(rf"\s*{name}\s*=", line):
            return i
    return None


def set_param(code: str, name: str, value) -> str:
    lines = code.splitlines()
    for i, line in enumerate(lines):
        m = re.match(rf"(\s*{name}\s*=\s*)([^#]*?)(\s*#.*)?$", line)
        if m:
            lines[i] = f"{m.group(1)}{value!r}{m.group(3) or ''}"
            break
    return "\n".join(lines) + "\n"


def _fmt(v):
    return f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


# ---------------------------------------------------------------- helpers
def _corner_tool(radius, tools):
    """Largest end mill that fits an inside corner of this radius."""
    fit = [t for t in tools if t["d"] <= 2 * radius + 1e-9]
    return fit[-1] if fit else None


def _corner_fix(depth, tools, max_r):
    """Smallest corner radius whose tool can also reach the full depth."""
    for t in tools:
        if t["reach"] >= depth:
            r = math.ceil(t["d"] / 2 * 1.1 * 2) / 2   # tool radius + ~10 %, rounded up to 0.5
            if r < max_r:
                return r, t
    return None, None


def _faces(part, pred):
    return [f.index for f in part.faces if pred(f)]


def _issue(check, severity, title, faces, measured, limit, designer, machinist,
           param=None, new_value=None, fix_text="", lead=0, code=None, changes=None):
    return {
        "check": check, "severity": severity, "title": title, "face_ids": faces,
        "changes_face_ids": sorted(changes) if changes is not None else faces,   # faces the fix would move or reshape
        "measured": measured, "limit": limit,
        "explanation": designer, "explanation_machinist": machinist,
        "code_line": param_line(code, param) if (code and param) else None,
        "suggested_fix": None if param is None else {
            "description": fix_text, "param": param, "new_value": new_value,
            "code_diff": None,           # filled in by analyze()
            "cost_impact_usd": None,     # filled in by fix_costs() / POST /api/fix_costs
        },
        "_lead": lead,
    }


# ---------------------------------------------------------------- rule sets
def _rules_sensor_bracket(p, part, shop, code):
    tools = end_mills(shop)
    small = tools[0] if tools else {"id": "-", "d": 3.0, "reach": 12.0}
    issues = []
    R, D, Wl = p["CORNER_R"], p["DEPTH"], p["WALL"]
    py = p["W"] / 2 - Wl - p["POCKET_W"] / 2
    in_pocket = lambda f: abs(f.center[0]) <= p["POCKET_L"] / 2 + 0.1 and abs(f.center[1] - py) <= p["POCKET_W"] / 2 + 0.1
    pocket_faces = _faces(part, lambda f: in_pocket(f) and -p["H"] / 2 + 1e-3 < f.center[2] < p["H"] / 2 - 1e-3 and not (f.kind == "CYLINDER" and f.radius == 2.5))

    tool = _corner_tool(R, tools)
    if tool is None:
        r_fix, t_fix = _corner_fix(D, tools, min(p["POCKET_L"], p["POCKET_W"]) / 2)
        issues.append(_issue(
            "internal_corner_radius", "high", "Inside corners are too sharp to cut",
            _faces(part, lambda f: f.kind == "CYLINDER" and f.axis[2] > 0.99 and abs(f.radius - R) < 1e-3 and in_pocket(f)),
            {"value": R, "unit": "mm"}, {"value": small["d"] / 2, "unit": "mm", "source": f"smallest end mill {small['id']} (Ø{_fmt(small['d'])})"},
            f"The pocket corners are R{_fmt(R)} mm. A round cutter can't make a corner tighter than its own radius, and the shop's smallest cutter is Ø{_fmt(small['d'])} mm. "
            + (f"R{_fmt(r_fix)} lets the shop use the Ø{_fmt(t_fix['d'])} mm cutter, which also reaches the full depth." if r_fix else ""),
            f"R{_fmt(R)} < R{_fmt(small['d']/2)} ({small['id']}). No end mill in the library fits. "
            + (f"At R{_fmt(r_fix)}: {t_fix['id']} Ø{_fmt(t_fix['d'])}, reach {_fmt(t_fix['reach'])} ≥ depth {_fmt(D)}." if r_fix else "Would need EDM."),
            "CORNER_R", r_fix, f"Round the inside corners to R{_fmt(r_fix)} mm", 2, code))
        tool = small

    if D > tool["reach"]:
        issues.append(_issue(
            "deep_pocket", "medium", "Pocket is deeper than the cutter can reach",
            _faces(part, lambda f: f.kind == "PLANE" and f.normal == (0, 0, 1) and abs(f.center[2] - (p["H"] / 2 - D)) < 1e-3),
            {"value": D, "unit": "mm"}, {"value": tool["reach"], "unit": "mm", "source": f"reach of {tool['id']} (Ø{_fmt(tool['d'])})"},
            f"The pocket is {_fmt(D)} mm deep, but the cutter that fits these corners only reaches {_fmt(tool['reach'])} mm. "
            "Either make the pocket shallower or round the corners more (the corner fix solves this too).",
            f"Depth {_fmt(D)} > reach {_fmt(tool['reach'])} of {tool['id']}. Long-reach tool needed, or chatter on the walls.",
            "DEPTH", tool["reach"], f"Reduce pocket depth to {_fmt(tool['reach'])} mm", 0, code, changes=pocket_faces))

    if Wl < shop["min_wall_mm"]:
        new_w = shop["min_wall_mm"] + 1.0
        issues.append(_issue(
            "thin_wall", "high", "Side wall is too thin",
            _faces(part, lambda f: f.kind == "PLANE" and f.normal and abs(f.normal[1]) > 0.99
                   and (abs(f.center[1] - p["W"] / 2) < 1e-3 or abs(f.center[1] - (p["W"] / 2 - Wl)) < 1e-3)),
            {"value": Wl, "unit": "mm"}, {"value": shop["min_wall_mm"], "unit": "mm", "source": f"minimum wall, {shop['material']}"},
            f"One side of the pocket leaves only {_fmt(Wl)} mm of material. Walls that thin flex and vibrate while cutting, so they come out wavy or break. "
            f"Moving the pocket to leave {_fmt(new_w)} mm keeps the pocket the same size.",
            f"Wall {_fmt(Wl)} < min {_fmt(shop['min_wall_mm'])} ({shop['material']}). Needs light finishing passes and support; scrap risk.",
            "WALL", new_w, f"Shift the pocket to leave a {_fmt(new_w)} mm wall", 1, code, changes=pocket_faces))
    return issues


def _rules_motor_plate(p, part, shop, code):
    tools = end_mills(shop)
    small = tools[0] if tools else {"id": "-", "d": 3.0, "reach": 12.0}
    issues = []
    R, T = p["SLOT_CORNER_R"], p["T"]
    in_slot = lambda f: abs(f.center[0] + 30) <= p["SLOT_W"] / 2 + 0.1 and abs(f.center[1]) <= p["SLOT_L"] / 2 + 0.1

    if _corner_tool(R, tools) is None:
        r_fix, t_fix = _corner_fix(T, tools, p["SLOT_W"] / 2)
        sharp = R <= 0
        faces = (_faces(part, lambda f: f.kind == "PLANE" and f.normal and abs(f.normal[2]) < 0.01 and in_slot(f)) if sharp
                 else _faces(part, lambda f: f.kind == "CYLINDER" and abs(f.radius - R) < 1e-3 and in_slot(f)))
        issues.append(_issue(
            "internal_corner_radius", "high", "Slot has sharp inside corners",
            faces, {"value": R, "unit": "mm"}, {"value": small["d"] / 2, "unit": "mm", "source": f"smallest end mill {small['id']} (Ø{_fmt(small['d'])})"},
            ("The slot's inside corners are perfectly sharp. " if sharp else f"The slot's inside corners are R{_fmt(R)} mm. ")
            + f"A spinning cutter always leaves a rounded corner at least as big as its radius. R{_fmt(r_fix)} matches the shop's Ø{_fmt(t_fix['d'])} mm cutter."
            + " If a square part must fit in the slot, ask the shop about dog-bone corners.",
            f"Sharp corners (R0) not millable; EDM or dog-bone relief needed. At R{_fmt(r_fix)}: {t_fix['id']}, reach {_fmt(t_fix['reach'])} ≥ {_fmt(T)}.",
            "SLOT_CORNER_R", r_fix, f"Round the slot corners to R{_fmt(r_fix)} mm", 2, code,
            changes=_faces(part, lambda f: in_slot(f) and (f.kind == "CYLINDER" or (f.normal and abs(f.normal[2]) < 0.01)))))

    d = p["PIN_D"]
    need = max(shop["min_drill_mm"], T / shop["max_drill_depth_ratio"])
    if d < need - 1e-9:
        new_d = math.ceil(need * 10) / 10
        issues.append(_issue(
            "small_hole", "high", "Pin hole is too small and too deep",
            _faces(part, lambda f: f.kind == "CYLINDER" and abs(f.radius - d / 2) < 1e-3),
            {"value": d, "unit": "mm"}, {"value": new_d, "unit": "mm", "source": f"min drill Ø{_fmt(shop['min_drill_mm'])}, max depth {shop['max_drill_depth_ratio']}×Ø"},
            f"The Ø{_fmt(d)} mm hole goes {_fmt(T)} mm deep. Drills that thin snap easily, and the shop's smallest is Ø{_fmt(shop['min_drill_mm'])} mm. "
            f"Ø{_fmt(new_d)} mm is the smallest size the shop can drill to this depth reliably.",
            f"Ø{_fmt(d)} < min drill Ø{_fmt(shop['min_drill_mm'])}; depth ratio {T/d:.1f}× > {shop['max_drill_depth_ratio']}×. Micro drill + peck cycle or reaming if the size is functional.",
            "PIN_D", new_d, f"Enlarge the pin hole to Ø{_fmt(new_d)} mm", 1, code))

    if p.get("SIDE_HOLE") and shop["axes"] < 4:
        issues.append(_issue(
            "extra_setup", "medium", "Side hole needs the part flipped",
            _faces(part, lambda f: f.kind == "CYLINDER" and f.axis[0] > 0.99),
            {"value": 2, "unit": "setups"}, {"value": 1, "unit": "setup", "source": f"{shop['axes']}-axis machine"},
            "Everything else can be cut from the top in one go. The hole on the side means the machinist has to unclamp, rotate and re-zero the part, "
            "which adds cost and a little alignment error. If it can move to the top face, or be added by hand, the part gets cheaper.",
            f"Hole axis ∥ X, not reachable on {shop['axes']}-axis from +Z. Second setup on side face, re-indicate. +1 fixture.",
            "SIDE_HOLE", False, "Remove the side hole (or accept a second setup)", 1, code,
            changes=sorted(set(_faces(part, lambda f: f.kind == "CYLINDER" and f.axis[0] > 0.99))
                           | set(_faces(part, lambda f: f.center[0] > p["L"] / 2 - 10.5 and abs(f.center[1]) < 3 and abs(f.center[2]) < 3)))))
    return issues


RULES = {"sensor_bracket": _rules_sensor_bracket, "motor_plate": _rules_motor_plate}


# ---------------------------------------------------------------- public API
def load_part(code: str) -> geo.Part:
    return geo.run_cadquery(code)


def analyze(code: str, part: geo.Part, shop: dict, locked: list[str] | None = None,
            verdicts: dict | None = None, intents: list[dict] | None = None, material: str | None = None) -> dict:
    """Return the issue report (see the handoff doc for the JSON contract).

    Checks are stub rules; cost comes from the team cost model (backend/cost.py).
    material: the designer's material; defaults to the shop's.
    """
    locked, verdicts = locked or [], verdicts or {}
    material = material or shop["material"]
    kind = sample_kind(code)
    base = {"part_id": part.part_id, "machine_profile": f"{shop['name']} · {shop['machine']}", "status": part.status}
    if part.status != "ok":
        return {**base, "message": part.message, "summary": None, "issues": []}

    params = read_params(code)
    rules = RULES.get(kind)
    notices = []
    issues = []
    if rules:
        try:
            issues = rules(params, part, shop, code)
        except KeyError as e:
            notices.append(f"Missing parameter {e}; checks skipped.")
    else:
        notices.append("The stub analyzer only knows the sample parts. Geometry loaded; checks run once the real analyzer is connected.")

    now = cost.unit_cost(part, material)
    if not now["ok"]:
        notices.append(now["message"])
    locked_params = set().union(*(LOCK_GROUPS[g] for g in locked if g in LOCK_GROUPS)) if locked else set()
    for i, iss in enumerate(issues, 1):
        iss["id"] = f"ISS-{i:03d}"
        iss["shop_verdict"] = verdicts.get(iss["check"])
        fx = iss["suggested_fix"]
        if fx:
            old = params.get(fx["param"])
            fx["code_diff"] = f"- {fx['param']} = {old!r}\n+ {fx['param']} = {fx['new_value']!r}"
            fx["conflicts"] = conflicts_for(iss, intents or [], old)
            fx["blocked_by_intent"] = any(c["effect"] == "blocks" for c in fx["conflicts"])
            fx["blocked_by_lock"] = fx["param"] in locked_params or fx["blocked_by_intent"]
            # Priced separately by fix_costs() (slow: one build + cost model run per fix).
            fx["cost_pending"] = now["ok"] and fx["new_value"] is not None

    open_issues = [i for i in issues if i["shop_verdict"] != "handle"]
    lead = 5 + max([i["_lead"] for i in issues] or [0])   # placeholder: the cost model has no lead time
    for i in issues:
        i.pop("_lead")

    return {
        **base,
        "notice": " ".join(notices) or None,
        "bbox_mm": part.bbox,
        "summary": {
            "issue_count": len(open_issues),
            "high_count": sum(1 for i in open_issues if i["severity"] == "high"),
            "est_lead_days": lead,
            **cost.summary_fields(now),
        },
        "issues": issues,
    }


def fix_costs(code: str, report: dict, material: str) -> dict[str, float | None]:
    """Each pending fix's change to the unit cost: cost model on the fixed code minus now.

    Returns {issue id: USD or None (can't be priced)}. Builds every fixed variant in
    parallel, then prices them one by one (the cost model's OCC work isn't thread-safe).
    """
    pending = [i for i in report.get("issues", []) if (i.get("suggested_fix") or {}).get("cost_pending")]
    if not pending:
        return {}
    now = cost.unit_cost(load_part(code), material)
    fixed_codes = {i["id"]: apply_fix(code, i) for i in pending}
    geo.prebuild(list(fixed_codes.values()))
    out = {}
    for iid, fixed_code in fixed_codes.items():
        fixed = load_part(fixed_code)
        after = cost.unit_cost(fixed, material) if fixed.status == "ok" else {"ok": False}
        out[iid] = round(after["total_cost_usd"] - now["total_cost_usd"], 2) if now["ok"] and after["ok"] else None
    return out


def apply_fix(code: str, issue: dict) -> str:
    fx = issue.get("suggested_fix")
    if not fx or fx.get("new_value") is None:
        return code
    return set_param(code, fx["param"], fx["new_value"])


def face_colors(report: dict, selected: str | None = None) -> dict:
    """Color faces by severity. With an issue selected, only its faces are colored."""
    colors = {}
    for iss in report.get("issues", []):
        if selected and iss["id"] != selected:
            continue
        if iss.get("shop_verdict") == "handle":
            c = geo.RESOLVED
        else:
            c = geo.HIGH if iss["severity"] == "high" else geo.MEDIUM
        for f in iss["face_ids"]:
            colors.setdefault(f, c)
    return colors
