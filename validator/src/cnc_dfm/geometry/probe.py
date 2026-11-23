"""`cnc-dfm probe`: model → features.json. Recognizers run in the coverage-plan priority order."""

import math

from ..request import Context
from . import access, binding, edges, holes, loader, pockets, walls
from .brep import PRINCIPAL, Model, dot, parallel, principal_name, r3, unit
from .common import EXACT_MM, finalize

# Selectors whose recognizer ran (D-34). Thread selectors come from critical features (D-35).
RECOGNIZED = sorted({
    "hole", "drilled_hole", "blind_hole", "blind_drilled_hole", "partial_hole", "hole_on_curved_face",
    "hole_or_pocket_near_wall", "machined_feature", "milled_feature", "pocket", "cavity", "deep_cavity",
    "opposing_pocket_walls", "end_milled_slot", "slot_or_keyway", "wall", "unsupported_wall",
    "internal_vertical_corner", "floor_fillet", "bottom_fillet", "outside_edge", "machined_surface", "undercut",
    "tapped_hole", "blind_tapped_hole", "thread",
})  # fmt: skip
DRAFT_DEG = (
    0.1,
    20.0,
)  # a planar face this far off a principal axis is a draft / taper, not a chamfer (D-42)


def _allowed(ctx: Context):
    setups = ctx.machine.get("setups")
    if setups:
        return [s for s in setups if isinstance(s, str)]
    return list(PRINCIPAL)  # D-26


def _items(model, feats, face_access):
    by_type = {}
    for f in feats:
        for s in f["selectors"]:
            by_type.setdefault(s, []).append(f)
    drafts = []
    for f in model.faces:
        if f.kind == "plane":
            off = min(
                math.degrees(math.acos(min(1.0, abs(dot(unit(f.normal), v))))) for v in PRINCIPAL.values()
            )
            if DRAFT_DEG[0] <= off <= DRAFT_DEG[1]:
                drafts.append(f.index)
        elif f.kind == "cone" and math.degrees(abs(f.semi_angle)) <= DRAFT_DEG[1]:
            drafts.append(f.index)
    hole_faces = {i for f in by_type.get("hole", []) for i in f["faces"]}
    pocket_walls = {
        i
        for f in by_type.get("cavity", [])
        for i in f["faces"]
        if not (model.faces[i].kind == "plane" and parallel(model.faces[i].normal, f["location"]["axis"]))
    }
    crossing = any(j in pocket_walls for i in hole_faces for j in model.neighbours[i])
    extremes = [
        f
        for f in model.faces
        if f.kind == "plane"
        and principal_name(f.normal)
        and abs(
            dot(f.center, PRINCIPAL[principal_name(f.normal)])
            - max(dot(p, PRINCIPAL[principal_name(f.normal)]) for p in (model.bbox_min, model.bbox_max))
        )
        < 1e-3
    ]
    clamping = any(
        parallel(a.normal, b.normal) and dot(a.normal, b.normal) < 0 for a in extremes for b in extremes
    )
    return {
        "insert_body_in_model": len(model.shape.Solids()) > 1,
        "non_functional_freeform_surface": any(f.kind == "freeform" for f in model.faces),
        "non_functional_draft_or_taper": bool(drafts),
        "hole_cavity_intersection": crossing,
        "parallel_clamping_faces": clamping,
    }


def _adjacency(model, feats):
    owner = {}
    for f in feats:
        if f["type"] in ("machined_surface",):
            continue
        for i in f["faces"]:
            owner.setdefault(i, set()).add(f["feature_id"])
    for f in feats:
        if f["type"] == "machined_surface":
            continue
        near = set()
        for i in f["faces"]:
            near |= owner.get(i, set())
            for j in model.neighbours[i]:
                near |= owner.get(j, set())
        f["adjacent_feature_ids"] = sorted(near - {f["feature_id"]})


def _unrecognized(model, claimed):
    """Connected regions of faces no recognizer claimed (outer faces of the stock count as claimed)."""
    outside = set()
    for f in model.faces:
        name = principal_name(f.normal) if f.kind == "plane" else None
        if name:
            d = PRINCIPAL[name]
            if abs(dot(f.center, d) - max(dot(p, d) for p in (model.bbox_min, model.bbox_max))) < 1e-3:
                outside.add(f.index)
    free = [f.index for f in model.faces if f.index not in claimed | outside]
    regions, seen = [], set()
    for i in free:
        if i in seen:
            continue
        group, stack = [], [i]
        while stack:
            k = stack.pop()
            if k in seen or k not in free:
                continue
            seen.add(k)
            group.append(k)
            stack += list(model.neighbours[k])
        faces = sorted(group)
        f0 = model.faces[faces[0]]
        kinds = sorted({model.faces[k].kind for k in faces})
        regions.append(
            {
                "faces": faces,
                "point_mm": r3(f0.center),
                "area_mm2": round(sum(model.faces[k].area for k in faces), 3),
                "reason": f"{len(faces)} {'/'.join(kinds)} face(s) no recognizer claimed",
            }
        )
    return regions


def probe(req: dict, ctx: Context) -> dict:
    shape, digest, notes = loader.load(req["model"], ctx.options["timeout_s"])
    if notes is not None:
        req.setdefault("model_notes", notes)
    return inventory(shape, digest, req, ctx)


def inventory(shape, digest: str, req: dict, ctx: Context) -> dict:
    solids = shape.Solids()
    model = Model(solids[0] if len(solids) == 1 else shape)
    allowed = _allowed(ctx)
    extra = (
        [f.axis for f in model.faces if f.kind == "cylinder" and f.concave]
        if ctx.machine["config"] != "3-axis"
        else []
    )
    directions = access.candidate_directions(model, extra)
    fa = access.face_access(model, directions)

    feats = holes.recognize(
        model, fa
    )  # priority order: holes, walls, pockets (+corners, fillets), access, edges
    claimed = {i for f in feats for i in f["faces"]}
    feats += walls.recognize(model, fa)
    pocket_feats, owned = pockets.recognize(model, fa, allowed, claimed)
    feats += pocket_feats
    claimed |= owned
    feats += access.recognize(model, fa, directions, allowed)
    edge_feats = edges.recognize(model, fa, claimed)
    feats += edge_feats
    claimed |= {i for f in edge_feats for i in f["faces"]} | {
        i for f in feats if f["type"] == "wall" for i in f["faces"]
    }
    finalize(feats)
    _adjacency(model, feats)
    bindings = binding.bind(model, feats, req["critical_features"], ctx.options["binding_tolerance_mm"])

    corners = [f["parameters"]["corner_radius"] for f in feats if f["type"] == "internal_vertical_corner"]
    hole_d = {f["parameters"]["hole_diameter"] for f in feats if f["type"] == "hole"}
    gaps = [
        f["parameters"]["min_concave_radius_or_gap"]
        for f in feats
        if "min_concave_radius_or_gap" in f["parameters"]
    ]
    setups = access.min_setups(fa, allowed)
    size = list(model.size)
    params = {"bounding_box": size, "overall_dimensions": size, "setup_count": len(setups)}
    if corners:
        params["distinct_corner_radius_count"] = len({round(r, 3) for r in corners})
    if hole_d:
        params["distinct_hole_diameter_count"] = len(hole_d)
    if corners or gaps:
        params["min_concave_radius_or_gap"] = min([r for r in corners if r > 0] + gaps or [0.0])
    face_types = {}
    for f in model.faces:
        face_types[f.kind] = face_types.get(f.kind, 0) + 1
    return {
        "schema": "feature_inventory/1",
        "request_id": req["request_id"],
        "iteration": req["iteration"],
        "model": {"path": req["model"]["path"], "sha256": digest},
        "part": {
            "bbox_mm": {"min": r3(model.bbox_min), "max": r3(model.bbox_max), "size": r3(size)},
            "volume_mm3": round(shape.Volume(), 3),
            "solid_count": len(shape.Solids()),
            "face_count": len(model.faces),
            "face_types": dict(sorted(face_types.items())),
            "stock_estimate_mm": r3([math.ceil(x) for x in size]),
            "derived_setups": setups,
            "uncertainty_mm": EXACT_MM,
            "parameters": params,
            "items": _items(model, feats, fa),
        },
        "recognized_selectors": RECOGNIZED,
        "features": feats,
        "bindings": bindings,
        "unrecognized": _unrecognized(model, claimed),
    }
