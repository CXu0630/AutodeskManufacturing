"""Broken outside edges: chamfers (narrow plane or cone between two convex edges) and rounds (convex fillets).

Trap handled: a draft face is large and is not a chamfer (chamfers are narrow relative to their neighbours).
"""

import math

from .brep import dot, unit
from .common import access_of, feature

CONVEX = -0.01


def _angle(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, dot(unit(a), unit(b))))))


def recognize(model, face_access, claimed):
    feats = []
    for f in model.faces:
        if f.index in claimed:
            continue
        nb = model.neighbours[f.index]
        if f.kind == "plane" or (f.kind == "cone" and not f.concave):  # a countersink is concave
            convex = [model.faces[j] for j, c in nb.items() if c < CONVEX]
            if len(convex) < 2 or len(convex) != len(nb):
                continue
            if f.kind == "plane":
                # the two faces the chamfer bridges are oblique to it; end faces are square to it
                tilt = {g.index: _angle(f.normal, g.normal) for g in convex}
                big = sorted(
                    (g for g in convex if 1.0 < tilt[g.index] < 89.0), key=lambda g: g.area, reverse=True
                )[:2]
                if len(big) < 2 or f.area > 0.25 * min(g.area for g in big):
                    continue  # a narrow face square to its neighbours (plate side) is not a chamfer
                kind = "chamfer_45" if all(abs(tilt[g.index] - 45) <= 0.5 for g in big) else "chamfer_other"
            else:
                if f.area > 0.25 * min(g.area for g in sorted(convex, key=lambda g: g.area)[-2:]):
                    continue
                kind = "chamfer_45" if abs(math.degrees(abs(f.semi_angle)) - 45) <= 0.5 else "chamfer_other"
            feats.append(
                feature(
                    "outside_edge",
                    selectors=["outside_edge"],
                    faces=[f.index],
                    point=f.center,
                    params={"edge_break_type": kind},
                    recognizer="edge",
                    subtype="chamfer",
                    access=access_of([f.index], face_access),
                    confidence="heuristic",
                )
            )
        elif (
            f.kind in ("cylinder", "torus")
            and not f.concave
            and (f.kind == "torus" or f.arc_deg <= 180.5)
            and sum(abs(c) <= 0.01 for c in nb.values()) >= 2  # tangent to the two faces it rounds
            and all(c <= 0.01 for c in nb.values())  # and convex to the ends
        ):
            feats.append(
                feature(
                    "outside_edge",
                    selectors=["outside_edge"],
                    faces=[f.index],
                    point=f.center,
                    axis=f.axis,
                    params={"edge_break_type": "fillet"},
                    recognizer="edge",
                    subtype="round",
                    access=access_of([f.index], face_access),
                )
            )
    return feats
