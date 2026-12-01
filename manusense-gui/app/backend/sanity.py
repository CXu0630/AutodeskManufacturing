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


def _card(check: str, title: str, explanation: str, measured: str, limit: str, faces=()) -> dict:
    return {
        "check": check, "severity": "high", "title": title, "face_ids": list(faces), "changes_face_ids": list(faces),
        "measured": {"value": measured, "unit": ""}, "limit": {"value": limit, "unit": "", "source": "Manu-Sense part check"},
        "explanation": explanation, "explanation_machinist": f"{check}: {explanation}", "code_line": None,
        "suggested_fix": None, "rule_issue_ids": [], "places": 1, "strength": "shall", "target": None, "where": [],
        "related": [],
    }


def _nonmanifold_edges(shape) -> int:
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape.wrapped, TopAbs_EDGE, TopAbs_FACE, m)
    return sum(1 for i in range(1, m.Extent() + 1) if m.FindFromIndex(i).Size() > 2)


def _fmt(dims) -> str:
    return " × ".join(f"{float(v):g}" for v in dims) + " mm"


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
