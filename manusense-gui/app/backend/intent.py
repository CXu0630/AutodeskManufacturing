"""Design-intent vocabulary and how the checks respect it.

The vocabulary is served to the UI (`/api/taxonomy`) so the dropdowns and the
enforcement rules stay in one place. Rule of thumb for adding a property: only
make it "geometric" if the validator can measure it after a change; anything
else belongs in the free-text "why".
"""
from __future__ import annotations

STRICTNESS = [
    {"id": "locked", "label": "Locked", "hint": "Must not change"},
    {"id": "tolerance", "label": "± Tolerance", "hint": "May change within a limit"},
    {"id": "prefer", "label": "Prefer", "hint": "Keep if possible; trade-off needs a reason"},
    {"id": "free", "label": "Free", "hint": "Change as needed"},
]

# geometric=True: the checks enforce it. extra: one extra field shown in the panel.
PROPERTIES = {
    "plane": [
        {"id": "position_fixed", "label": "Position fixed", "hint": "Mating or datum surface: it may not move", "geometric": True},
        {"id": "size_fixed", "label": "Size fixed", "hint": "Thickness or distance to the opposite face", "geometric": True},
        {"id": "keep_clear", "label": "Keep clear", "hint": "No material may be added in front of it", "geometric": True},
        {"id": "functional_surface", "label": "Functional surface", "hint": "Finish matters; tell the machinist", "geometric": False,
         "extra": {"key": "use", "label": "Used for", "options": ["Sealing", "Sliding", "Visible / cosmetic", "Bearing load"]}},
    ],
    "cylinder": [
        {"id": "diameter_fixed", "label": "Diameter fixed", "hint": "Hole or boss size must not change", "geometric": True,
         "extra": {"key": "fit", "label": "Fit", "options": ["Clearance", "Press fit", "Slip fit", "Threaded"]}},
        {"id": "position_fixed", "label": "Position fixed", "hint": "Axis may not move", "geometric": True},
        {"id": "depth_flexible", "label": "Depth can change", "hint": "Relaxes depth for easier tooling", "geometric": False},
        {"id": "functional_surface", "label": "Functional surface", "hint": "Finish matters; tell the machinist", "geometric": False,
         "extra": {"key": "use", "label": "Used for", "options": ["Sealing", "Sliding", "Visible / cosmetic", "Bearing load"]}},
    ],
    "edge": [
        {"id": "length_fixed", "label": "Length fixed", "hint": "Edge length may not change", "geometric": True},
        {"id": "corner_sharp", "label": "Must stay sharp", "hint": "e.g. a square part fits into this corner", "geometric": True},
        {"id": "corner_round_limit", "label": "May be rounded up to…", "hint": "Largest radius allowed here", "geometric": True,
         "extra": {"key": "max_r", "label": "Max radius (mm)", "number": True}},
        {"id": "position_fixed", "label": "Position fixed", "hint": "Edge may not move", "geometric": True},
    ],
    "point": [
        {"id": "position_fixed", "label": "Position fixed", "hint": "Mounting or interface point", "geometric": True},
    ],
}

PART_BRIEF = {
    "priorities": ["Cost", "Lead time", "Weight", "Appearance", "Strength"],
}

# Parameters in the sample parts that are corner radii (for "may be rounded up to").
RADIUS_PARAMS = {"CORNER_R", "SLOT_CORNER_R"}


def taxonomy() -> dict:
    return {"strictness": STRICTNESS, "properties": PROPERTIES, "part_brief": PART_BRIEF}


def _prop(target_kind: str, prop_id: str) -> dict | None:
    for p in PROPERTIES.get(target_kind, []):
        if p["id"] == prop_id:
            return p
    return None


def target_kind(target: dict) -> str:
    if target.get("type") == "face":
        return "cylinder" if (target.get("fp") or {}).get("kind") == "CYLINDER" else "plane"
    return target.get("type", "")


def conflicts_for(issue: dict, intents: list[dict], old_value) -> list[dict]:
    """Which intents a suggested fix would violate (or bend)."""
    fx = issue.get("suggested_fix")
    if not fx:
        return []
    changed = set(issue.get("changes_face_ids") or issue.get("face_ids") or [])
    new_value = fx.get("new_value")
    delta = None
    if isinstance(new_value, (int, float)) and isinstance(old_value, (int, float)) and not isinstance(new_value, bool):
        delta = abs(new_value - old_value)
    out = []
    for it in intents or []:
        tgt = it.get("target") or {}
        kind = target_kind(tgt)
        prop = _prop(kind, it.get("property", ""))
        strict = it.get("strictness", "locked")
        if not prop or not prop["geometric"] or strict == "free" or tgt.get("id") is None:
            continue
        if tgt["type"] == "face":
            touches = tgt["id"] in changed
        elif tgt["type"] == "edge":
            touches = bool(set(tgt.get("faces") or []) & changed)
        else:
            touches = False          # point constraints go to the generator; the stub can't measure them
        if not touches:
            continue
        if prop["id"] == "corner_round_limit":
            max_r = (it.get("extra") or {}).get("max_r")
            if fx.get("param") not in RADIUS_PARAMS or max_r is None or (isinstance(new_value, (int, float)) and new_value <= float(max_r)):
                continue
        effect = "blocks"
        if strict == "prefer":
            effect = "warns"
        elif strict == "tolerance":
            tol = it.get("tolerance")
            if tol is not None and delta is not None and delta <= float(tol):
                continue
        out.append({"intent_id": it.get("id"), "label": prop["label"], "target": f'{tgt["type"]} {tgt["id"]}',
                    "strictness": strict, "effect": effect, "why": it.get("why", "")})
    return out
