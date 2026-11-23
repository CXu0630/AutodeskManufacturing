"""Pockets, internal vertical corners and floor fillets.

A concave fillet or sharp concave edge is a *floor* feature when some allowed setup direction d sees both it and a
neighbouring floor face whose outward normal is d (the end of the tool cuts it); otherwise it is a *vertical corner*
(the side of the tool leaves it). Traps handled: an outside round is convex and never a corner; the inside edge of an
L-bracket is a floor-wall edge from +Z, not a sharp vertical corner.
"""

import math

from OCP.BRepTools import BRepTools
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer

from .brep import PRINCIPAL, dot, edge_direction, edge_midpoint, parallel, principal_name, sub, unit
from .common import EXACT_MM, access_of, feature
from .holes import compound

CONCAVE, SMOOTH = 0.01, 0.01


def _level(p, d):
    return dot(p, d)


def _span(faces, d):
    ts = [_level(v.toTuple(), d) for f in faces for v in f.cq.Vertices()]
    return (min(ts), max(ts)) if ts else (0.0, 0.0)


def _is_floor_for(model, face, d, face_access, allowed):
    return (
        face.kind == "plane"
        and principal_name(face.normal) in allowed
        and dot(face.normal, d) > 1 - 1e-6
        and principal_name(d) in face_access[face.index]
    )


def classify_blends(model, face_access, allowed, claimed):
    """Concave fillets and sharp concave edges → corners [(faces, radius, axis, point)] and floor fillets."""
    corners, fillets = [], []
    for f in model.faces:
        if f.index in claimed or not f.concave or f.kind not in ("cylinder", "torus"):
            continue
        if f.kind == "cylinder" and f.arc_deg > 180.5:
            continue  # holes / partial holes
        floor = None
        for j in model.neighbours[f.index]:
            g = model.faces[j]
            seen = g.kind == "plane" and principal_name(g.normal) in allowed
            seen = seen and principal_name(g.normal) in face_access[f.index]
            seen = seen and principal_name(g.normal) in face_access[g.index]
            if seen and (f.kind == "torus" or not parallel(f.axis, g.normal)):
                floor = g  # one allowed setup sees the fillet and its floor: the end of the tool cuts it
                break
        if f.kind == "torus" or floor is not None:
            walls = [model.faces[j] for j in model.neighbours[f.index] if floor is None or j != floor.index]
            fillets.append({"face": f, "floor": floor, "walls": walls})
        elif principal_name(f.axis):
            lo, hi = f.axial_range()
            mid = _virtual_sharp(
                model, f, tuple(a + (lo + hi) / 2 * b for a, b in zip(f.axis_point, unit(f.axis)))
            )
            corners.append(
                {
                    "faces": [f.index],
                    "radius": f.radius,
                    "axis": f.axis,
                    "point": mid,
                    "walls": list(model.neighbours[f.index]),
                }
            )
    for e, a, b, conv in model.edges:
        if conv <= CONCAVE or a.kind != "plane" or b.kind != "plane":
            continue
        ed = edge_direction(e)
        if ed is None or principal_name(ed) is None:
            continue
        floor_edge = any(
            _is_floor_for(model, x, PRINCIPAL[n], face_access, allowed) and n in face_access[y.index]
            for x, y in ((a, b), (b, a))
            for n in allowed
            if abs(dot(PRINCIPAL[n], ed)) < 1e-6
        )
        if not floor_edge:
            corners.append(
                {
                    "faces": [],
                    "radius": 0.0,
                    "axis": ed,
                    "point": edge_midpoint(e),
                    "walls": [a.index, b.index],
                }
            )
    return corners, fillets


def _virtual_sharp(model, f, axis_mid):
    """Where the two walls a corner fillet blends would meet: stable when only the radius changes (fingerprints)."""
    walls = [
        model.faces[j]
        for j in model.neighbours[f.index]
        if model.faces[j].kind == "plane" and abs(dot(model.faces[j].normal, unit(f.axis))) < 1e-6
    ]
    if len(walls) != 2:
        return axis_mid
    n1, n2 = unit(walls[0].normal), unit(walls[1].normal)
    if 1 + dot(n1, n2) < 1e-6:
        return axis_mid  # slot end: the walls are parallel and never meet
    k = -f.radius / (1 + dot(n1, n2))  # solve n_i · c = n_i · p - r for c = p + k (n1 + n2)
    return tuple(p + k * (a + b) for p, a, b in zip(axis_mid, n1, n2))


def _outer_edge_convexity(model, floor):
    wire = BRepTools.OuterWire_s(floor.topo)
    conv = []
    ex = TopExp_Explorer(wire, TopAbs_EDGE)
    while ex.More():
        for e, a, b, c in model.edges:
            if e.IsSame(ex.Current()):
                conv.append(c)
                break
        ex.Next()
    return conv


def recognize(model, face_access, allowed, claimed):
    """Returns (features, claimed face indices)."""
    corners, fillets = classify_blends(model, face_access, allowed, claimed)
    fillet_faces = {x["face"].index for x in fillets}
    corner_faces = {i for c in corners for i in c["faces"]}
    pockets, used = [], set(claimed)
    for floor in model.faces:
        if floor.kind != "plane" or floor.index in used:
            continue
        name = principal_name(floor.normal)
        if name not in allowed or name not in face_access[floor.index]:
            continue
        d = PRINCIPAL[name]
        top = max(_level(p, d) for p in (model.bbox_min, model.bbox_max))
        level = _level(floor.center, d)
        if level >= top - 1e-3:
            continue  # on the outside of the part
        walls, frontier = set(), [floor.index]
        while frontier:
            i = frontier.pop()
            for j, c in model.neighbours[i].items():
                g = model.faces[j]
                if j in walls or j == floor.index or j in claimed or c < -SMOOTH:
                    continue
                if g.kind == "plane" and abs(dot(g.normal, d)) > 0.5:
                    continue  # another floor (stepped pocket) or a ceiling
                if dot(g.normal, d) < -0.02 and g.kind == "plane":
                    continue
                walls.add(j)
                frontier.append(j)
        if not walls:
            continue
        outer = _outer_edge_convexity(model, floor)
        closed = bool(outer) and all(c > -SMOOTH for c in outer)
        wall_faces = [model.faces[j] for j in sorted(walls)]
        depth = _span(wall_faces, d)[1] - level
        if depth <= 1e-3:
            continue
        pockets.append(
            {"floor": floor, "walls": wall_faces, "d": d, "dir": name, "depth": depth, "closed": closed}
        )
        used |= {floor.index}
    feats, owned = [], set()
    for p in pockets:
        feats.append(_pocket_feature(model, p, corners, face_access))
        owned |= {p["floor"].index} | {w.index for w in p["walls"]}
    for c in corners:
        owner = next(
            (
                p
                for p in pockets
                if set(c["walls"]) & ({w.index for w in p["walls"]} | {p["floor"].index}) and p["closed"]
            ),
            None,
        )
        params = {"corner_radius": c["radius"]}
        if owner:
            params["pocket_depth"] = owner["depth"]
        acc = access_of(c["faces"] or c["walls"], face_access)
        feats.append(
            feature(
                "internal_vertical_corner",
                selectors=["internal_vertical_corner"],
                faces=c["faces"] or c["walls"],
                point=c["point"],
                axis=c["axis"],
                params=params,
                recognizer="internal_corner",
                access=acc,
                subtype="sharp" if c["radius"] == 0 else "radiused",
            )
        )
    for x in fillets:
        f, floor = x["face"], x["floor"]
        pocket = next((p for p in pockets if f.index in {w.index for w in p["walls"]}), None)
        pocket_corners = [
            c["radius"] for c in corners if pocket and set(c["walls"]) & {w.index for w in pocket["walls"]}
        ]
        params = {"floor_fillet_radius": f.radius}
        if x["walls"] and floor is not None:
            wall = next((w for w in x["walls"] if w.kind == "plane"), None)
            if wall is not None:  # angle between the wall and floor normals: 90 for a square wall
                cosine = max(-1.0, min(1.0, dot(unit(wall.normal), unit(floor.normal))))
                params["wall_floor_angle"] = round(math.degrees(math.acos(cosine)), 2)
        if pocket_corners:
            params["corner_radius"] = min(pocket_corners)
        feats.append(
            feature(
                "floor_fillet",
                selectors=["floor_fillet", "bottom_fillet"],
                faces=[f.index],
                point=f.center,
                axis=f.axis,
                params=params,
                recognizer="floor_fillet",
                access=access_of([f.index], face_access),
                confidence="exact" if floor else "heuristic",
            )
        )
    return feats, owned | corner_faces | fillet_faces


def _facing_pairs(walls, d):
    """Planar walls facing each other across the void, with their gap."""
    planes = [w for w in walls if w.kind == "plane" and abs(dot(w.normal, d)) < 0.02]
    out = []
    for i, a in enumerate(planes):
        for b in planes[i + 1 :]:
            if dot(a.normal, b.normal) < -1 + 1e-6 and dot(a.normal, sub(b.center, a.center)) > 0:
                out.append((a, b, abs(dot(a.normal, sub(b.center, a.center)))))
    return out


def _pocket_feature(model, p, corners, face_access):
    floor, walls, d = p["floor"], p["walls"], p["d"]
    pairs = _facing_pairs(walls, d)
    if pairs:
        width, conf = min(g for _, _, g in pairs), "exact"
    else:  # e.g. a round pocket: smallest in-plane extent of the floor
        bb = floor.cq.BoundingBox()
        dims = [x for x, ax in zip((bb.xlen, bb.ylen, bb.zlen), (0, 1, 2)) if abs(d[ax]) < 0.5]
        width, conf = min(dims), "heuristic"
    wall_ids = {w.index for w in walls}
    radii = [c["radius"] for c in corners if set(c["walls"]) & wall_ids and c["radius"] > 0]
    tilt = [dot(w.normal, d) for w in walls if w.kind == "plane"]
    profile = (
        "wider_at_top"
        if any(t > 0.02 for t in tilt)
        else ("wider_at_bottom" if any(t < -0.02 for t in tilt) else "straight")
    )
    params = {
        "pocket_depth": p["depth"],
        "cavity_depth": p["depth"],
        "feature_depth": p["depth"],
        "cavity_width": width,
        "min_gap_between_features": width,
        "min_concave_radius_or_gap": min(radii + [width / 2]),
        "width_profile": profile,
        "plane_normal_alignment": "principal_axis",
    }
    selectors = ["milled_feature", "machined_feature"]
    if p["closed"]:
        ftype, subtype = "pocket", "closed"
        selectors += ["pocket", "cavity"]
        if p["depth"] > 4 * width:
            selectors.append("deep_cavity")
    elif pairs:
        ftype, subtype = "end_milled_slot", "slot"
        selectors += ["end_milled_slot", "slot_or_keyway"]
        params["slot_depth"] = p["depth"]
        pair_normals = [a.normal for a, _, _ in pairs]
        round_ends = [
            w
            for w in walls
            if w.kind == "cylinder"
            and w.concave
            and abs(w.arc_deg - 180) < 1
            and abs(2 * w.radius - width) < 1e-3
        ]
        square_ends = [
            w
            for w in walls
            if w.kind == "plane"
            and abs(dot(w.normal, d)) < 0.02
            and all(abs(dot(w.normal, n)) < 0.02 for n in pair_normals)
        ]
        if round_ends or square_ends:  # a channel open at both ends has no end geometry
            params["end_geometry"] = "cutter_formed_radius" if round_ends and not square_ends else "square"
    else:
        ftype, subtype = "milled_feature", "step"
    if pairs:
        selectors.append("opposing_pocket_walls")
        params["gap"] = width
    touching = {j for i in wall_ids | {floor.index} for j in model.neighbours[i]}
    others = [
        f
        for f in model.faces
        if f.index not in wall_ids | touching | {floor.index}
        and not (f.kind == "plane" and parallel(f.normal, d))
    ]
    lateral = [w for w in walls if not (w.kind == "plane" and parallel(w.normal, d))]
    if others and lateral:
        params["material_to_wall"] = model.distance(compound(lateral), compound(others))
        selectors.append("hole_or_pocket_near_wall")
    faces = [floor.index] + sorted(wall_ids)
    return feature(
        ftype,
        selectors=selectors,
        faces=faces,
        point=floor.center,
        axis=d,
        params=params,
        recognizer="pocket",
        subtype=subtype,
        access=access_of(faces, face_access),
        confidence=conf,
        uncertainty=EXACT_MM if conf == "exact" else 0.01,
    )
