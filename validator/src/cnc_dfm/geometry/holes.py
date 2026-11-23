"""Hole recognizer: coaxial concave cylinders → one hole (counterbores and steps stay one feature).

Traps handled: a counterbore is one hole, not two; through vs blind is decided by probing the axis beyond each end;
a cylinder arc of 180° or less is a corner fillet or slot end, not a hole.
"""

import math

from OCP.BRep import BRep_Builder
from OCP.TopoDS import TopoDS_Compound

from .brep import add, cross, dot, edge_midpoint, norm, parallel, principal_name, sub, unit
from .common import EXACT_MM, access_of, feature

FULL = 359.0
STANDARD_POINT_DEG = (118.0, 135.0)  # common twist-drill point angles (D-41)
PROBE_MM = 0.05


def _axis_key(f):
    a = unit(f.axis)
    if a[[abs(x) for x in a].index(max(abs(x) for x in a))] < 0:
        a = tuple(-x for x in a)
    return a


def _coaxial(f, g):
    if not parallel(f.axis, g.axis):
        return False
    d = sub(g.axis_point, f.axis_point)
    return norm(cross(d, unit(f.axis))) < 1e-4


def _t(p, origin, a):
    return dot(sub(p, origin), a)


def compound(faces):
    c, b = TopoDS_Compound(), BRep_Builder()
    b.MakeCompound(c)
    for f in faces:
        b.Add(c, f.topo)
    return c


def recognize(model, face_access):
    cyl = [f for f in model.faces if f.kind == "cylinder" and f.concave]
    # group faces of one cylinder (revolves can split a bore into two half faces)
    groups = []
    for f in cyl:
        for g in groups:
            if _coaxial(g[0], f) and abs(g[0].radius - f.radius) < 1e-4:
                g.append(f)
                break
        else:
            groups.append([f])
    sections = [g for g in groups if sum(f.arc_deg for f in g) >= FULL]
    partial = [g for g in groups if 180.0 + 0.5 < sum(f.arc_deg for f in g) < FULL]
    # coaxial sections of different radii (counterbore, stepped bore) form one hole
    holes = []
    for s in sorted(sections, key=lambda g: g[0].radius):
        for h in holes:
            if _coaxial(h[0][0], s[0]):
                h.append(s)
                break
        else:
            holes.append([s])
    feats = [_hole(model, h, face_access) for h in holes]
    feats += [_partial(model, g, face_access) for g in partial]
    return [f for f in feats if f]


def _ends(model, faces, origin, a):
    ts = []
    for f in faces:
        lo, hi = f.axial_range()
        shift = _t(f.axis_point, origin, a) if f.axis_point != origin else 0.0
        sgn = 1 if dot(unit(f.axis), a) > 0 else -1
        ts += [shift + sgn * lo, shift + sgn * hi]
    return min(ts), max(ts)


def _hole(model, sections, face_access):
    drilled = sections[0]  # smallest radius
    a = _axis_key(drilled[0])
    origin = drilled[0].axis_point
    all_faces = [f for s in sections for f in s]
    closing = _end_faces(model, {f.index for f in all_faces}, a)
    cones = [model.faces[i] for i in sorted(closing) if model.faces[i].kind == "cone"]
    t0, t1 = _ends(model, all_faces + cones, origin, a)  # probe past a drill point, not into it
    d0, d1 = _ends(model, drilled, origin, a)
    open0 = not model.inside(add(origin, a, t0 - PROBE_MM))
    open1 = not model.inside(add(origin, a, t1 + PROBE_MM))
    if not (open0 or open1):
        return None  # internal void, not a machinable hole
    through = open0 and open1
    entry_key = "lo" if open0 and not open1 else "hi"
    entry_dir = a if entry_key == "hi" else tuple(-x for x in a)
    radius = drilled[0].radius
    depth = d1 - d0
    ids = {f.index for f in all_faces}

    # neighbours at each end: entry / exit faces and the bottom
    end_faces = {"lo": [], "hi": []}
    for e, fa, fb, conv in model.edges:
        for mine, other in ((fa, fb), (fb, fa)):
            if mine.index in ids and other.index not in ids:
                tm = _t(edge_midpoint(e), origin, a)
                end_faces["lo" if abs(tm - t0) <= abs(tm - t1) else "hi"].append((other, conv))
    entry = _rim(model, [f for f, c in end_faces[entry_key] if c < 0], ids, a)  # rim edges are convex
    exits = (
        _rim(model, [f for f, c in end_faces["lo" if entry_key == "hi" else "hi"] if c < 0], ids, a)
        if through
        else []
    )
    params = {
        "hole_diameter": 2 * radius,
        "hole_depth": depth,
        "hole_type": "through" if through else "blind",
        "plane_normal_alignment": "principal_axis" if principal_name(a) else "oblique",
    }
    selectors = ["hole", "drilled_hole", "machined_feature"]
    if not through:
        selectors += ["blind_hole", "blind_drilled_hole"]
        bottom = [f for f, c in end_faces["lo" if entry_key == "hi" else "hi"]]
        params["bottom_geometry"] = _bottom(bottom)
    rims = entry + exits
    if rims and all(f.kind == "plane" for f in rims):
        params["entry_face_type"] = "planar"
        params["axis_to_entry_exit_normal_angle"] = round(
            max(math.degrees(math.acos(min(1.0, abs(dot(unit(f.normal), a))))) for f in rims), 2
        )
    elif rims:
        params["entry_face_type"] = "curved"
        selectors.append("hole_on_curved_face")
    wall_dist = _material_to_wall(
        model, drilled, ids, {f.index for f, _ in end_faces["lo"] + end_faces["hi"]}, a
    )
    if wall_dist is not None:
        params["material_to_wall"] = wall_dist
        selectors.append("hole_or_pocket_near_wall")
    subtype = ("counterbored" if len(sections) > 1 else "plain") + ("_through" if through else "_blind")
    faces = sorted(ids | closing)
    return feature(
        "hole",
        selectors=selectors,
        faces=faces,
        point=add(origin, a, t1 if entry_key == "hi" else t0),
        axis=entry_dir,
        params=params,
        recognizer="hole",
        subtype=subtype,
        access=access_of([f.index for f in drilled], face_access),
    )


def _end_faces(model, ids, a):
    """Faces that belong to the hole: coaxial cones (drill point, chamfer, countersink) and flat bottoms /
    counterbore shoulders (planes square to the axis whose every neighbour is part of the hole)."""
    extra = set()
    for i in ids:
        for j in model.neighbours[i]:
            g = model.faces[j]
            if j in ids:
                continue
            coaxial_cone = g.kind == "cone" and parallel(g.axis, a)
            closing_plane = (
                g.kind == "plane" and parallel(g.normal, a) and all(k in ids for k in model.neighbours[j])
            )
            if coaxial_cone or closing_plane:
                extra.add(j)
    return extra


def _rim(model, faces, ids, a):
    """Entry / exit faces; a coaxial chamfer or countersink cone is looked through to the face it meets."""
    out = []
    for f in faces:
        if f.kind == "cone" and parallel(f.axis, a):
            out += [
                model.faces[j]
                for j, c in model.neighbours[f.index].items()
                if j not in ids and model.faces[j].kind != "cone" and c < -0.01
            ]
        else:
            out.append(f)
    return out


def _bottom(faces):
    cones = [f for f in faces if f.kind == "cone"]
    if cones:
        included = 180.0 - 2 * math.degrees(abs(cones[0].semi_angle))
        alt = 2 * math.degrees(abs(cones[0].semi_angle))
        if any(abs(x - s) <= 1.0 for s in STANDARD_POINT_DEG for x in (included, alt)):
            return "conical_standard_drill_point"
        return "conical_other"
    if faces and all(f.kind == "plane" for f in faces):
        return "flat"
    return "other"


def _material_to_wall(model, drilled, ids, end_ids, a):
    """Smallest distance from the drilled bore to any other face that is not an end face or parallel to the axis
    normal (i.e. a lateral wall)."""
    others = [
        f
        for f in model.faces
        if f.index not in ids and f.index not in end_ids and not (f.kind == "plane" and parallel(f.normal, a))
    ]
    if not others:
        return None
    return model.distance(compound(drilled), compound(others))


def _partial(model, group, face_access):
    """A hole broken by the part edge: 180° < arc < 360°. H-05.2 fraction = arc / 360."""
    f = group[0]
    a = _axis_key(f)
    arc = sum(g.arc_deg for g in group)
    lo, hi = f.axial_range()
    params = {
        "hole_diameter": 2 * f.radius,
        "hole_depth": hi - lo,
        "hole_area_inside_material": arc / 360.0,
        "hole_area": 1.0,
    }
    return feature(
        "partial_hole",
        selectors=["partial_hole", "hole"],
        faces=[g.index for g in group],
        point=add(f.axis_point, a, (lo + hi) / 2),
        axis=a,
        params=params,
        recognizer="hole",
        confidence="heuristic",
        uncertainty=EXACT_MM,
        access=access_of([g.index for g in group], face_access),
    )
