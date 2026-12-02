"""Whole-part checks the validator doesn't make, as UI issue cards: one solid, a valid shape, plausible units, fits.

A part that fails these isn't a single machinable piece (or isn't in mm), so its other results mean little;
the cards are HIGH and come first. Check ids start with "PART-" so they can't collide with ruleset ids.
"""
from __future__ import annotations

from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape

TINY_MM = 2.0   # a part under 2 mm across was very likely drawn in metres or inches


def _card(check: str, title: str, explanation: str, measured: str, limit: str, faces=(), where=(),
          fix_hint: str | None = None) -> dict:
    return {
        "check": check, "severity": "high", "title": title, "face_ids": list(faces), "changes_face_ids": list(faces),
        "measured": {"value": measured, "unit": ""}, "limit": {"value": limit, "unit": "", "source": "Manu-Sense part check"},
        "explanation": explanation, "explanation_machinist": f"{check}: {explanation}", "code_line": None,
        "suggested_fix": None, "rule_issue_ids": [], "places": 1, "strength": "shall", "target": None,
        "where": [list(w) for w in where], "related": [], "fix_hint": fix_hint,
    }


def _nonmanifold_edges(shape) -> int:
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape.wrapped, TopAbs_EDGE, TopAbs_FACE, m)
    return sum(1 for i in range(1, m.Extent() + 1) if m.FindFromIndex(i).Size() > 2)


def _fmt(dims) -> str:
    return " × ".join(f"{float(v):g}" for v in dims) + " mm"


# What the shop's own tools can't do as drawn (cost-model quote tooling): cards, HIGH, so the verdict can't say
# "Makeable" above a quote that says no tool reaches (usability round 3, R3-5).
TOOL_CARDS = {
    "reach": ("TOOL-01", "No end mill in the shop reaches this deep",
              "The feature is {depth_mm:g} mm deep through a {opening_mm:g} mm opening, and the longest end mill that fits "
              "is Ø{tool_mm:g} × {reach_mm:g} mm. It needs a long-reach cutter or EDM (ask the shop), or a shallower or "
              "wider feature.", "{depth_mm:g} mm deep", "≤ {reach_mm:g} mm reach"),
    "opening": ("TOOL-02", "Opening narrower than the shop's smallest end mill",
                "The tool can't enter a {opening_mm:g} mm opening: the shop's smallest end mill is Ø{tool_mm:g}. Widen it, "
                "or ask the shop about a smaller cutter.", "{opening_mm:g} mm", "≥ {tool_mm:g} mm"),
    "hole": ("TOOL-03", "Hole smaller than any tool in the shop",
             "No drill or end mill in the shop is Ø{bore_mm:g} or smaller. Make it a stocked drill size, or ask the shop.",
             "Ø{bore_mm:g} mm", "a stocked drill"),
    "corner": ("TOOL-04", "Inside corners tighter than the shop's smallest cutter",
               "A round cutter leaves its own radius in an inside corner. The shop's smallest end mill is Ø{tool_mm:g}, so "
               "these R{radius_mm:g} corners come out at least R{small:g}. Make them R{small:g} or more (a little more is "
               "cheaper), or ask the shop about a smaller cutter.", "R{radius_mm:g} mm", "≥ R{small:g} mm"),
}


def tool_cards(problems: list[dict], faces) -> list[dict]:
    """HIGH cards for the quote's tooling problems. faces: geometry.FaceInfo list, to colour holes and corners."""
    out = []
    for p in problems:
        if p.get("kind") not in TOOL_CARDS:
            continue
        check, title, why, measured, limit = TOOL_CARDS[p["kind"]]
        v = {**p, "small": p.get("tool_mm", 0) / 2}
        r = p.get("radius_mm") or (p.get("bore_mm") or 0) / 2
        ids = [f.index for f in faces if r and f.kind == "CYLINDER" and f.radius and abs(f.radius - r) < 0.01]
        out.append(_card(check, f"{title}", why.format(**v), measured.format(**v), limit.format(**v), ids, [p["at"]],
                         "Change it by hand (the agent fixes rule findings), or ask the shop about special tooling."))
    # one card per kind and size: four tight corners are one finding in four places
    merged: dict[tuple, dict] = {}
    for c in out:
        k = (c["check"], c["measured"]["value"])
        if k in merged:
            m = merged[k]
            m["face_ids"] = m["changes_face_ids"] = sorted(set(m["face_ids"]) | set(c["face_ids"]))
            m["where"] += c["where"]
            m["places"] += 1
        else:
            merged[k] = c
    for c in merged.values():
        if c["places"] > 1:
            c["title"] += f" ({c['places']} places)"
    return list(merged.values())


def check(part, envelope_mm=None, machine: tuple[str, list[float]] | None = None) -> list[dict]:
    """Cards for a built geometry.Part. envelope_mm: the designer's max size; machine: (name, travel x, y, z)."""
    shape, cards = part.shape, []
    solids = shape.Solids()
    if len(solids) != 1:
        cards.append(_card("PART-01", f"Part: {len(solids)} separate solids" if solids else "Part: no solid",
                           "A machined part is one piece cut from one block. Join the bodies (union) or check them "
                           "as separate parts; an insert or a second part needs its own drawing.",
                           str(len(solids)), "= 1"))
    nm = _nonmanifold_edges(shape)
    if nm or not BRepCheck_Analyzer(shape.wrapped).IsValid():
        cards.append(_card("PART-02", "Part: invalid solid" + (f" ({nm} edge{'s' if nm > 1 else ''} shared by more than two faces)" if nm else ""),
                           "The shape isn't a valid closed solid (bodies touching along an edge or at a point, or "
                           "a broken boolean). No shop can make a zero-thickness connection: overlap the bodies or "
                           "separate them.", f"{nm} non-manifold edges" if nm else "invalid", "valid solid"))
    dims = sorted(part.bbox, reverse=True)
    if dims and dims[0] < TINY_MM:
        cards.append(_card("PART-03", f"Part: only {dims[0]:g} mm across",
                           "CadQuery works in millimetres. A part this small was probably drawn in metres or inches: "
                           "scale it by 1000 (m) or 25.4 (in).", _fmt(part.bbox), f"≥ {TINY_MM:g} mm"))
    if machine and machine[1]:
        name, travel = machine
        if any(d > t for d, t in zip(dims, sorted(travel, reverse=True))):
            cards.append(_card("PART-04", f"Part: bigger than the {name}",
                               "The part doesn't fit the machine's travel in any orientation. Split it, or send it to "
                               "a shop with a larger machine.", _fmt(part.bbox), f"≤ {_fmt(travel)}"))
    if envelope_mm and all(v for v in envelope_mm):
        if any(d > e + 1e-6 for d, e in zip(part.bbox, envelope_mm)):
            cards.append(_card("PART-05", "Part: bigger than your max size",
                               "The part is larger than the maximum size in your part brief (step 1, Whole part).",
                               _fmt(part.bbox), f"≤ {_fmt(envelope_mm)}"))
    return cards
