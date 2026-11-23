"""Feature and direction vocabulary for the FabriCAD labels. No dependencies."""

from __future__ import annotations

import re

# Feature vocabulary from the FabriCAD descriptions (docs/cost-model.md). Order of the
# milling prefixes matters: longer "Durchgehender ..." prefixes first.
MILLING_TYPES = [
    ("Durchgehender zweiseitig abgeschrägter Absatz", "through_shoulder_chamfer2"),
    ("Durchgehender abgeschrägter Absatz", "through_shoulder_chamfer"),
    ("Durchgehender Schlitz-Stufe", "through_slot_step"),
    ("Durchgehender Absatz", "through_shoulder"),
    ("Rechteckige Tasche", "rect_pocket"),
    ("Tasche mit abgerundeten Endflächen", "rounded_pocket"),
    ("Tasche für Sechskantmutter", "hex_pocket"),
    ("Langloch", "slot"),
    ("O-Ring-Nut", "oring_groove"),
    ("Abgerundete Viertelstufe", "rounded_corner_step"),
    ("Dreieckige Stufe an Ecke", "tri_corner_step"),
    ("Rechteckige Stufe an Ecke", "rect_corner_step"),
]
HOLE_TYPES = ["hole_cbore_thread", "hole_cbore", "hole_csk_thread", "hole_csk", "hole_fit"]
FEATURE_TYPES = ["none"] + [n for _, n in MILLING_TYPES] + HOLE_TYPES + ["other_milling", "other_hole"]
HOLE_IDS = {FEATURE_TYPES.index(n) for n in HOLE_TYPES + ["other_hole"]}
DIRECTIONS = ["+x", "-x", "+y", "-y", "+z", "-z", "other"]


def feature_type(text: str, process: str) -> str:
    if process == "drilling":
        thread = "Gewinde" in text
        if "Passung" in text:
            return "hole_fit"
        if "zylindrischer Senkung" in text:
            return "hole_cbore_thread" if thread else "hole_cbore"
        if "Senkung" in text:
            return "hole_csk_thread" if thread else "hole_csk"
        return "other_hole"
    for prefix, name in MILLING_TYPES:
        if text.startswith(prefix):
            return name
    return "other_milling"


def thread_size(text: str) -> float | None:
    m = re.search(r"M(\d+(?:\.\d+)?) Gewinde", text)
    return float(m.group(1)) if m else None


def direction_index(d: tuple | None) -> int:
    if d is None:
        return DIRECTIONS.index("other")
    for i, name in enumerate(DIRECTIONS[:6]):
        axis = "xyz".index(name[1])
        if d[axis] == (1.0 if name[0] == "+" else -1.0) and sum(map(abs, d)) == 1:
            return i
    return DIRECTIONS.index("other")
