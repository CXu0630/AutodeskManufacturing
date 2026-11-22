"""Walls: thin material between two opposing planar faces, whatever cuts made them.

A thin wall is rarely made by one cut (a pocket next to the outside, two pockets side by side, a rib), so walls are
found by measuring between every pair of antiparallel planar faces with material between them, not from features.
A pair is a wall when its thickness is under half the smaller side of the overlap.

ponytail: overlap uses the faces' in-plane bounding boxes; L-shaped or holed faces can over-report overlap, which
the BRepExtrema check catches (true distance > plane gap → pair skipped).
"""

from .brep import add, cross, dot, parallel, sub, unit
from .common import EXACT_MM, access_of, feature

Z = (0.0, 0.0, 1.0)


def _basis(n):
    u = unit(cross(n, (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 1.0, 0.0)))
    return u, unit(cross(n, u))


def _rect(face, u, v):
    pts = [p.toTuple() for p in face.cq.Vertices()]
    us, vs = [dot(p, u) for p in pts], [dot(p, v) for p in pts]
    return min(us), max(us), min(vs), max(vs)


def recognize(model, face_access, up=Z):
    planes = [f for f in model.faces if f.kind == "plane" and f.area > 1e-6]
    feats = []
    for i, a in enumerate(planes):
        for b in planes[i + 1 :]:
            if dot(a.normal, b.normal) > -1 + 1e-6:
                continue
            gap = dot(a.normal, sub(a.center, b.center))  # > 0: material between (normals point away)
            if gap <= 1e-6:
                continue
            u, v = _basis(a.normal)
            ra, rb = _rect(a, u, v), _rect(b, u, v)
            ou = min(ra[1], rb[1]) - max(ra[0], rb[0])
            ov = min(ra[3], rb[3]) - max(ra[2], rb[2])
            if ou <= 1e-6 or ov <= 1e-6 or gap >= 0.5 * min(ou, ov):
                continue
            mid_uv = (
                (max(ra[0], rb[0]) + min(ra[1], rb[1])) / 2,
                (max(ra[2], rb[2]) + min(ra[3], rb[3])) / 2,
            )
            plane_a = dot(a.center, a.normal)
            mid = add(add(tuple(mid_uv[0] * x for x in u), v, mid_uv[1]), a.normal, plane_a - gap / 2)
            if not model.inside(mid):
                continue
            if model.distance(a.topo, b.topo) > gap + 1e-3:
                continue  # projections overlap only in their bounding boxes
            params = {"wall_thickness": gap}
            vertical = abs(dot(a.normal, up)) < 0.02
            if vertical:
                params["wall_height"] = ov if abs(dot(v, up)) > abs(dot(u, up)) else ou
            faces = [a.index, b.index]
            acc = access_of(faces, face_access)
            feats.append(
                feature(
                    "wall",
                    selectors=["wall"],
                    faces=faces,
                    point=mid,
                    axis=a.normal,
                    params=params,
                    recognizer="wall",
                    access=acc,
                    uncertainty=EXACT_MM,
                )
            )
            if vertical and not parallel(a.normal, up):
                # ponytail: "unsupported" is not decided (no support analysis); low confidence → W-02 is a review item
                feats.append(
                    feature(
                        "unsupported_wall",
                        selectors=["unsupported_wall"],
                        faces=faces,
                        point=mid,
                        axis=a.normal,
                        params=dict(params),
                        recognizer="wall",
                        access=acc,
                        confidence="low",
                        uncertainty=EXACT_MM,
                    )
                )
    return feats
