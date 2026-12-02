"""Pickable geometry for the web viewer, plus stable references to faces and edges.

Face and edge numbers change whenever a CadQuery script is edited and rebuilt
(the "topological naming problem"). A design-intent label therefore stores a
geometric fingerprint of what it points at, and `match_targets()` finds the same
entity again in the rebuilt part.
"""
from __future__ import annotations

import math

from .geometry import Part

TESS_TOL, TESS_ANG = 0.05, 0.2


def _r(v, n=3):
    return round(float(v), n)


def _vec(v):
    return [_r(v.x), _r(v.y), _r(v.z)]


# ------------------------------------------------------------------ fingerprints
def face_fp(info) -> dict:
    fp = {"kind": info.kind, "center": [_r(c) for c in info.center], "area": _r(info.area, 2)}
    if info.normal:
        fp["normal"] = list(info.normal)
    if info.axis:
        fp["axis"] = list(info.axis)
    if info.radius is not None:
        fp["radius"] = _r(info.radius)
    return fp


def _edge_fp(edge) -> dict:
    kind = edge.geomType()
    mid = edge.positionAt(0.5)
    a, b = edge.startPoint(), edge.endPoint()
    d = b - a
    ln = d.Length
    fp = {"kind": kind, "center": _vec(mid), "length": _r(edge.Length(), 3)}
    if kind == "LINE" and ln > 1e-9:
        fp["dir"] = [_r(abs(d.x / ln)), _r(abs(d.y / ln)), _r(abs(d.z / ln))]
    if kind == "CIRCLE":
        try:
            fp["radius"] = _r(edge.radius())
        except Exception:
            pass
    return fp


# ------------------------------------------------------------------ mesh payload
def mesh_payload(part: Part) -> dict:
    """Everything the viewer needs to draw and pick faces, edges and points."""
    shape = part.shape
    faces_occ = shape.Faces()
    edges_occ = shape.Edges()

    # edge index lookup (shared edges have the same hash and are isSame)
    by_hash: dict[int, list[int]] = {}
    for j, e in enumerate(edges_occ):
        by_hash.setdefault(e.hashCode(), []).append(j)

    def edge_index(e):
        for j in by_hash.get(e.hashCode(), []):
            if edges_occ[j].isSame(e):
                return j
        return None

    edge_faces: dict[int, list[int]] = {j: [] for j in range(len(edges_occ))}
    faces = []
    for i, (f, info) in enumerate(zip(faces_occ, part.faces)):
        verts, tris = f.tessellate(TESS_TOL, TESS_ANG)
        for e in f.Edges():
            j = edge_index(e)
            if j is not None and i not in edge_faces[j]:
                edge_faces[j].append(i)
        faces.append({
            "id": i, "fp": face_fp(info),
            "positions": [c for p in verts for c in (_r(p.x, 4), _r(p.y, 4), _r(p.z, 4))],
            "indices": [k for t in tris for k in t],
        })

    edges = []
    for j, e in enumerate(edges_occ):
        n = 2 if e.geomType() == "LINE" else max(8, min(64, int(e.Length() / 0.6)))
        pts = [_vec(e.positionAt(t / (n - 1))) for t in range(n)]
        edges.append({"id": j, "fp": _edge_fp(e), "points": pts, "faces": edge_faces[j]})

    vertices = [{"id": k, "fp": {"kind": "POINT", "center": _vec(v.Center())}} for k, v in enumerate(shape.Vertices())]
    bb = shape.BoundingBox()
    return {
        "part_id": part.part_id, "bbox": list(part.bbox),
        "bounds": {"min": [_r(bb.xmin), _r(bb.ymin), _r(bb.zmin)], "max": [_r(bb.xmax), _r(bb.ymax), _r(bb.zmax)]},
        "faces": faces, "edges": edges, "vertices": vertices,
    }


# ------------------------------------------------------------------ re-matching
def _dist(a, b):
    return math.dist(a, b)


def _score(old: dict, new: dict, diag: float) -> float | None:
    """Lower is better; None means 'not the same kind of thing'."""
    if old.get("kind") != new.get("kind"):
        return None
    for key in ("normal", "axis", "dir"):
        if key in old and key in new:
            if sum(abs(x - y) for x, y in zip(old[key], new[key])) > 0.05:
                return None
    d = _dist(old["center"], new["center"]) / max(diag, 1e-6)
    size_key = "area" if "area" in old else ("length" if "length" in old else None)
    s = 0.0
    if size_key and old.get(size_key):
        s = abs(new.get(size_key, 0) - old[size_key]) / max(old[size_key], 1e-6)
    r = 0.0
    if "radius" in old and "radius" in new and old["radius"]:
        r = abs(new["radius"] - old["radius"]) / max(old["radius"], 1e-6)
    return d * 4 + min(s, 2) * 0.5 + min(r, 4) * 0.25


def match_targets(intents: list[dict], payload: dict) -> dict:
    """For each intent target, find the entity in the rebuilt part.

    Returns {intent_id: {"status": same|moved|lost, "id": new_id|None}}.
    """
    pools = {"face": payload["faces"], "edge": payload["edges"], "point": payload["vertices"]}
    lo, hi = payload["bounds"]["min"], payload["bounds"]["max"]
    diag = _dist(lo, hi)
    out = {}
    taken: dict[str, set] = {"face": set(), "edge": set(), "point": set()}
    # Labels on one entity (a hole's position and its diameter) share its match; without this the second label
    # found the face taken and re-attached to another one.
    seen: dict[tuple, dict] = {}
    for it in intents:
        tgt = it.get("target") or {}
        ttype, fp = tgt.get("type"), tgt.get("fp")
        if ttype not in pools or not fp:
            continue
        key = (ttype, tgt.get("id"), repr(sorted(fp.items())))
        if key in seen:
            out[it["id"]] = seen[key]
            continue
        best, best_s = None, None
        for ent in pools[ttype]:
            if ent["id"] in taken[ttype]:
                continue
            s = _score(fp, ent["fp"], diag)
            if s is not None and (best_s is None or s < best_s):
                best, best_s = ent, s
        if best is None or best_s > 1.2:
            out[it["id"]] = seen[key] = {"status": "lost", "id": None}
            continue
        taken[ttype].add(best["id"])
        shift = _dist(fp["center"], best["fp"]["center"])
        reshaped = any(abs(fp.get(k, 0) - best["fp"].get(k, 0)) > 0.05 * max(abs(fp.get(k, 0)), 1e-6)
                       for k in ("area", "length", "radius"))
        if fp.get("kind") == "PLANE" and fp.get("normal"):
            # A plane moves when its offset along the normal changes. Its centre also shifts when holes in it move
            # (round 3: the bottom datum "moved 0.1 mm" while it stayed put), so an in-plane shift alone counts as a
            # move only when the face slid as a whole (over 1 mm, same area); otherwise it was reshaped.
            n = fp["normal"]
            off = abs(sum((a_ - b_) * c for a_, b_, c in zip(fp["center"], best["fp"]["center"], n)))
            same_area = abs(fp.get("area", 0) - best["fp"].get("area", 0)) <= 0.01 * max(fp.get("area", 0), 1e-6)
            moved = off > 0.05 or (shift > 1.0 and same_area)
            reshaped = reshaped or (not moved and shift > 0.05)
        else:
            moved = shift > 0.05
        status = "moved" if moved else ("reshaped" if reshaped else "same")
        hit = {"status": status, "id": best["id"], "fp": best["fp"]}
        if ttype == "edge":
            hit["faces"] = best.get("faces", [])
        out[it["id"]] = seen[key] = hit
    return out
