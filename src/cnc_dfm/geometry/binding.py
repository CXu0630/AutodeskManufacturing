"""Critical-feature binding by geometry: point_mm (required), direction and type; CadQuery selector only breaks ties.

Face indices are never locators. A point binds to a feature when it lies on or inside it: for holes, within the bore
(radius + tolerance) and its axial extent; otherwise inside the feature's face bounding box grown by the tolerance.
"""

import math

import cadquery as cq

from .brep import cross, dot, norm, sub, unit

THREAD_SELECTORS = ("tapped_hole", "thread")
CF_TYPE_TO_SELECTORS = {"tapped_hole": {"hole"}, "blind_tapped_hole": {"blind_hole"}, "thread": {"hole"},
                        "thread_or_insert": {"hole"}, "insert": {"hole"}}  # fmt: skip


def _bbox(model, faces):
    bb = cq.Compound.makeCompound([model.faces[i].cq for i in faces]).BoundingBox()
    return (bb.xmin, bb.ymin, bb.zmin), (bb.xmax, bb.ymax, bb.zmax)


def _contains(model, feat, point, tol):
    p = feat["parameters"]
    axis = feat["location"]["axis"]
    if "hole_diameter" in p and axis:
        a, origin = unit(axis), feat["location"]["point_mm"]
        rel = sub(point, origin)
        radial = norm(cross(rel, a))
        t = dot(rel, a)  # origin is the entry; the hole runs along -axis
        return radial <= p["hole_diameter"] / 2 + tol and -p.get("hole_depth", 0) - tol <= t <= tol
    lo, hi = _bbox(model, feat["faces"])
    return all(lo[i] - tol <= point[i] <= hi[i] + tol for i in range(3))


def _selector_faces(model, selector, cands):
    """Faces the selector picks among the tied candidates' faces (D-43): ">X" = the candidate farthest in +X."""
    pool = cq.Compound.makeCompound([model.faces[i].cq for f in cands for i in f["faces"]])
    try:
        picked = cq.Workplane(obj=pool).faces(selector).vals()
    except Exception:  # noqa: BLE001 - a bad selector string must not crash the probe; it just can't break ties
        return None
    return {model.face_of(x.wrapped).index for x in picked}


def bind(model, features, critical_features, tol):
    bindings = []
    for cf in critical_features:
        wanted = CF_TYPE_TO_SELECTORS.get(cf["type"], {cf["type"]})
        loc = cf["locator"]
        cands = [
            f for f in features if wanted & set(f["selectors"]) and _contains(model, f, loc["point_mm"], tol)
        ]
        if loc.get("direction") and cands:
            d = unit(loc["direction"])
            cands = [
                f
                for f in cands
                if not f["location"]["axis"]
                or abs(dot(d, unit(f["location"]["axis"]))) >= math.cos(math.radians(5))
            ]
        if len(cands) > 1 and loc.get("selector"):
            picked = _selector_faces(model, loc["selector"], cands)
            if picked:
                narrowed = [f for f in cands if set(f["faces"]) & picked]
                cands = narrowed or cands
        ranked = sorted(
            cands, key=lambda f: (math.dist(f["location"]["point_mm"], loc["point_mm"]), f["feature_id"])
        )
        candidates = [
            {
                "feature_id": f["feature_id"],
                "distance_mm": round(math.dist(f["location"]["point_mm"], loc["point_mm"]), 3),
            }
            for f in ranked
        ]
        if len(ranked) == 1:
            f = ranked[0]
            f["critical_feature_id"] = cf["id"]
            if cf.get("thread"):
                f["selectors"] = sorted(
                    set(f["selectors"])
                    | set(THREAD_SELECTORS)
                    | ({"blind_tapped_hole"} if "blind_hole" in f["selectors"] else set())
                )
            bindings.append(
                {
                    "cf_id": cf["id"],
                    "status": "bound",
                    "feature_id": f["feature_id"],
                    "candidates": candidates,
                    "reason": "",
                }
            )
        elif ranked:
            bindings.append(
                {
                    "cf_id": cf["id"],
                    "status": "ambiguous",
                    "feature_id": None,
                    "candidates": candidates,
                    "reason": f"{len(ranked)} {'/'.join(sorted(wanted))} features contain the point; add direction or selector",
                }
            )
        else:
            bindings.append(
                {
                    "cf_id": cf["id"],
                    "status": "not_found",
                    "feature_id": None,
                    "candidates": [],
                    "reason": f"no {'/'.join(sorted(wanted))} feature contains {loc['point_mm']} within {tol} mm",
                }
            )
    return bindings
