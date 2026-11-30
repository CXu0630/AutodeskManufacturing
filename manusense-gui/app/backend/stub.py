"""Analyzer behind the API: the issue-report JSON the UI is built against.

Checks come from the team validator (backend/checks.py), cost from the team cost
model (backend/cost.py). Fixes are still the stub's parameter rewrites; the
validator suggests none, so they wait for the designer agent.
"""
from __future__ import annotations

import ast
import re

from . import checks, cost
from . import geometry as geo
from .intent import conflicts_for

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


# ---------------------------------------------------------------- public API
def load_part(code: str) -> geo.Part:
    return geo.run_cadquery(code)


def analyze(code: str, part: geo.Part, shop: dict, locked: list[str] | None = None,
            verdicts: dict | None = None, intents: list[dict] | None = None, material: str | None = None) -> dict:
    """Return the issue report (see the handoff doc for the JSON contract).

    Checks come from the validator (backend/checks.py); cost from the cost model (backend/cost.py).
    material: the designer's material; defaults to the shop's.
    """
    locked, verdicts = locked or [], verdicts or {}
    material = material or shop["material"]
    base = {"part_id": part.part_id, "machine_profile": f"{shop['name']} · {shop['machine']}", "status": part.status}
    if part.status != "ok":
        return {**base, "message": part.message, "summary": None, "issues": []}

    params = read_params(code)
    notices = []
    res = checks.check(code, shop, material, lambda name: param_line(code, name))
    if "error" in res:
        notices.append(f"Validator could not check the part: {res['error']}")
    issues = res.get("issues", [])
    if res.get("user_items"):
        notices.append(f"{len(res['user_items'])} items the validator couldn't settle need a person: "
                       + "; ".join(res["user_items"]))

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
    lead = 5   # placeholder: nothing predicts lead time yet

    return {
        **base,
        "notice": " ".join(notices) or None,
        "bbox_mm": part.bbox,
        "verdict": res.get("verdict"),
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
