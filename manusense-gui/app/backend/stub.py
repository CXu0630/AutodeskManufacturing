"""Analyzer behind the API: the issue-report JSON the UI is built against.

Checks come from the team validator (backend/checks.py), cost from the team cost
model (backend/cost.py). Fixes are still the stub's parameter rewrites; the
validator suggests none, so they wait for the designer agent.
"""
from __future__ import annotations

import re

from . import checks, cost, sanity
from . import geometry as geo

DEFAULT_MATERIAL = "Aluminum 6061"

LOCK_GROUPS = {
    "Overall size": {"L", "W", "H", "T"},
    "Pocket depth": {"DEPTH"},
    "Hole sizes": {"PIN_D", "BORE_D", "SIDE_HOLE_D"},
    "Side features": {"SIDE_HOLE"},
}
LOCK_OPTIONS = list(LOCK_GROUPS)


# ---------------------------------------------------------------- parameters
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


def card_key(iss: dict) -> str:
    """A card's identity across checks: rule id, title without the place count, and the measured value. Issue
    numbers (ISS-001) are renumbered on every check, and one rule can give several cards with the same title
    (two hole sizes). A new measurement is a new finding, so the shop's call on the old one doesn't carry over."""
    title = re.sub(r" [(]\d+ places[)]$", "", iss["title"])
    return f"{iss['check']}|{title}|{iss['measured']['value']}"


# ---------------------------------------------------------------- public API
def load_part(code: str) -> geo.Part:
    return geo.run_cadquery(code)


def analyze(code: str, part: geo.Part, shop: dict, locked: list[str] | None = None,
            verdicts: dict | None = None, intents: list[dict] | None = None, material: str | None = None,
            review: bool = False, usage: dict | None = None, quantity: int = 1,
            envelope_mm: list | None = None, llm: dict | None = None) -> dict:
    """Return the issue report (see the handoff doc for the JSON contract).

    Checks come from the validator (backend/checks.py); cost from the cost model (backend/cost.py).
    material: the designer's material (the brief's).
    review: also run the validator's LLM review on `llm` (slow, paid; raises ReviewError).
    usage: optional dict that gets the review's token counts (backend/llm_usage.py).
    llm: the review's provider and client from the UI's API keys (backend/keys.py), or None.
    quantity: the job size the price is quoted for. envelope_mm: the designer's max size.
    verdicts: the machinist's call per card key (rule id + title), so two cards of one rule are answered apart.
    """
    locked, verdicts = locked or [], verdicts or {}
    material = material or DEFAULT_MATERIAL
    base = {"part_id": part.part_id, "machine_profile": f"{shop['name']} · {shop['machine']}", "status": part.status}
    if part.status != "ok":
        return {**base, "message": part.message, "summary": None, "issues": []}

    notices = []
    res = checks.check(code, shop, material, lambda name: param_line(code, name), review, usage, quantity, llm)
    if "error" in res:
        notices.append(f"Validator could not check the part: {res['error']}")
    issues = sanity.check(part, envelope_mm, checks.machine_travel(shop)) + res.get("issues", [])
    if res.get("shop_note"):
        notices.append(res["shop_note"])

    now = cost.unit_cost(part, material, quantity, shop)
    if now["ok"]:
        issues = issues + sanity.tool_cards(now["quote"].get("problems") or [], part.faces)
        # whole-part cards first, then what the shop's tools can't do, then the rest (HIGH first): a stable sort
        issues.sort(key=lambda i: (not i["check"].startswith("PART"), not i["check"].startswith("TOOL"), i["severity"] != "high"))
    # Not one valid solid in mm (separate bodies, invalid, drawn in metres): the feature checks and the price would
    # describe something else, so only the whole-part cards show and nothing is priced until it's fixed (round 3).
    if any(i["check"] in ("PART-01", "PART-02", "PART-03") for i in issues):
        issues = [i for i in issues if i["check"].startswith("PART")]
        notices.append("Other checks and the price are hidden until the part is one valid solid in millimetres.")
        now = {"ok": False}
    if not now["ok"] and now.get("message"):
        notices.append(now["message"])
    for i, iss in enumerate(issues, 1):
        iss["id"] = f"ISS-{i:03d}"
        iss["key"] = card_key(iss)
        iss["shop_verdict"] = verdicts.get(iss["key"])
        # The validator never says how to fix; the designer agent (backend/designer.py) proposes on request,
        # so there is no value to show or price in advance. Intents reach it as notes, not as a block here.
        if not iss["rule_issue_ids"]:   # whole-part cards (sanity.py): not the designer agent's work
            continue
        iss["suggested_fix"] = {"description": "the designer agent's change", "agent": True, "param": None,
                                "new_value": None, "code_diff": None, "conflicts": [], "blocked_by_intent": False,
                                "blocked_by_lock": False, "cost_pending": False, "cost_impact_usd": None}

    open_issues = [i for i in issues if i["shop_verdict"] != "handle"]

    return {
        **base,
        "notice": " ".join(notices) or None,
        "user_items": list(res.get("user_items") or []),   # the validator's own summaries (export, machinist)
        # The same items in plain words: {group: "judge" | "shop", rule, text}. Measured fails among them are cards.
        "person_items": list(res.get("person_items") or []),
        "feature_counts": res.get("feature_counts") or {},
        "bbox_mm": part.bbox,
        "verdict": res.get("verdict"),
        "reviewed": res.get("reviewed", False),
        "reviewed_at": res.get("reviewed_at"),   # local time of the validator agent's review, if any
        "summary": {
            "issue_count": len(open_issues),
            "high_count": sum(1 for i in open_issues if i["severity"] == "high"),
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
