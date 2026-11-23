"""FabriCAD -> training graphs: B-rep face-adjacency graph + per-face and per-part labels.

One graph per segment (run of consecutive milling/drilling steps, see approach.segments):
input = the part after the segment, labels = what the segment machined.

    python dataset.py OUT_DIR [--root SAMPLES_DIR] [--only 00000009,...]

Graph (numpy, pickled per segment):
  face_grid  [F, 7, G, G]  UV samples per face: xyz, normal, inside-face mask (UV-Net)
  face_attr  [F, 7]        surface type one-hot (plane, cylinder, cone, sphere, torus, other), log area
  edge_index [2, 2E]       face adjacency, both directions
  edge_grid  [2E, 6, G]    samples along the shared edge: xyz, unit tangent
  scale, center            coordinates are (x - center) / scale; axes are kept (directions matter)
Labels:
  face_type  [F]  FEATURE_TYPES index; 0 = not machined in this segment
  face_inst  [F]  feature instance id, -1 = not machined
  face_dir   [F]  DIRECTIONS index of the feature's primary approach direction, -1 = not machined
  edge_same  [2E] 1 if both faces belong to the same feature
  counts     {process: {"features", "clamps"}} and per-step truth for price evaluation
"""

from __future__ import annotations

import argparse
import math
import pickle
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepLProp import BRepLProp_SLProps
from OCP.BRepTools import BRepTools
from OCP.BRepTopAdaptor import BRepTopAdaptor_FClass2d
from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Sphere, GeomAbs_Torus
from OCP.gp import gp_Pnt, gp_Pnt2d, gp_Vec
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_IN, TopAbs_ON, TopAbs_REVERSED
from OCP.TopExp import TopExp
from OCP.TopoDS import TopoDS
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape, TopTools_IndexedMapOfShape

from approach import TOUCH_TOL, _point_on, openings, primary, segments
from estimate import estimate
from fabricad import DEFAULT_ROOT, load_sample
from vocab import FEATURE_TYPES, direction_index, feature_type, thread_size

G = 10  # samples per UV direction / along an edge

# ---------- B-rep -> graph ----------

_SURF = {GeomAbs_Plane: 0, GeomAbs_Cylinder: 1, GeomAbs_Cone: 2, GeomAbs_Sphere: 3, GeomAbs_Torus: 4}


def _face_grid(face) -> np.ndarray:
    umin, umax, vmin, vmax = BRepTools.UVBounds_s(face)
    surf = BRepAdaptor_Surface(face)
    cls = BRepTopAdaptor_FClass2d(face, 1e-6)
    rev = face.Orientation() == TopAbs_REVERSED
    out = np.zeros((7, G, G), np.float32)
    for i, u in enumerate(np.linspace(umin, umax, G)):
        for j, v in enumerate(np.linspace(vmin, vmax, G)):
            pr = BRepLProp_SLProps(surf, u, v, 1, 1e-6)
            p = pr.Value()
            out[0:3, i, j] = (p.X(), p.Y(), p.Z())
            if pr.IsNormalDefined():
                n = pr.Normal()
                s = -1.0 if rev else 1.0
                out[3:6, i, j] = (s * n.X(), s * n.Y(), s * n.Z())
            out[6, i, j] = float(cls.Perform(gp_Pnt2d(u, v)) in (TopAbs_IN, TopAbs_ON))
    return out


def _edge_grid(edge) -> np.ndarray:
    c = BRepAdaptor_Curve(edge)
    out = np.zeros((6, G), np.float32)
    for k, t in enumerate(np.linspace(c.FirstParameter(), c.LastParameter(), G)):
        p, v = gp_Pnt(), gp_Vec()
        c.D1(t, p, v)
        m = v.Magnitude() or 1.0
        out[:, k] = (p.X(), p.Y(), p.Z(), v.X() / m, v.Y() / m, v.Z() / m)
    return out


def brep_graph(shape: cq.Shape) -> tuple[dict, list[cq.Face]]:
    """Face-adjacency graph of a shape. Returns the arrays and the faces in graph order."""
    fmap = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape.wrapped, TopAbs_FACE, fmap)
    faces = [TopoDS.Face_s(fmap.FindKey(i)) for i in range(1, fmap.Extent() + 1)]
    emap = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape.wrapped, TopAbs_EDGE, TopAbs_FACE, emap)

    src, dst, egrid = [], [], []
    for i in range(1, emap.Extent() + 1):
        adj = sorted({fmap.FindIndex(f) - 1 for f in emap.FindFromIndex(i)})
        if len(adj) < 2:
            continue  # seam or free edge
        eg = _edge_grid(TopoDS.Edge_s(emap.FindKey(i)))
        for a in adj:
            for b in adj:
                if a != b:
                    src.append(a); dst.append(b); egrid.append(eg)

    fgrid = np.stack([_face_grid(f) for f in faces])
    attr = np.zeros((len(faces), 7), np.float32)
    cqfaces = [cq.Face(f) for f in faces]
    for k, (f, cf) in enumerate(zip(faces, cqfaces)):
        attr[k, _SURF.get(BRepAdaptor_Surface(f).GetType(), 5)] = 1
        attr[k, 6] = math.log1p(cf.Area())

    bb = shape.BoundingBox()
    center = np.array([bb.center.x, bb.center.y, bb.center.z], np.float32)
    scale = float(max(bb.xlen, bb.ylen, bb.zlen)) / 2 or 1.0
    fgrid[:, 0:3] = (fgrid[:, 0:3] - center[:, None, None]) / scale
    egrid = np.stack(egrid) if egrid else np.zeros((0, 6, G), np.float32)
    if len(egrid):
        egrid[:, 0:3] = (egrid[:, 0:3] - center[:, None]) / scale
    return {
        "face_grid": fgrid, "face_attr": attr,
        "edge_index": np.array([src, dst], np.int64).reshape(2, -1),
        "edge_grid": egrid.astype(np.float32),
        "scale": scale, "center": center,
    }, cqfaces


# ---------- labels ----------

def segment_graphs(sample_dir: Path) -> list[dict]:
    s = load_sample(sample_dir)
    out = []
    for k, (run, before, after) in enumerate(segments(s)):
        graph, faces = brep_graph(after)
        # every feature of the segment: removed volume and primary approach direction
        feats, state = [], before
        for step in run:
            for f in step.features:
                cur = cq.importers.importStep(str(s.substep_file(f.substep))).val()
                removed = state.cut(cur)
                feats.append({"step": step, "f": f, "removed": removed,
                              "dir": primary(openings(state, cur)),
                              "type": FEATURE_TYPES.index(feature_type(f.text, step.process))})
                state = cur
        # a final face belongs to the latest feature whose removed volume it bounds
        face_type = np.zeros(len(faces), np.int64)
        face_inst = -np.ones(len(faces), np.int64)
        face_dir = -np.ones(len(faces), np.int64)
        for i, face in enumerate(faces):
            v = cq.Vertex.makeVertex(*_point_on(face).toTuple())
            for j in range(len(feats) - 1, -1, -1):
                if not feats[j]["removed"].Solids():
                    continue  # empty boolean result (seen after welding)
                if feats[j]["removed"].distance(v) < TOUCH_TOL:
                    face_type[i], face_inst[i] = feats[j]["type"], j
                    face_dir[i] = direction_index(feats[j]["dir"])
                    break
        a, b = graph["edge_index"]
        edge_same = ((face_inst[a] >= 0) & (face_inst[a] == face_inst[b])).astype(np.float32)

        counts, steps = {}, []
        for step in run:
            fs = [x for x in feats if x["step"] is step]
            counts[step.process] = {"features": len(step.features), "clamps": step.clamps}
            steps.append({"process": step.process, "nr": step.nr, "cost": step.cost, "duration": step.duration,
                          "clamps": step.clamps, "features": len(step.features),
                          "threads_mm": [t for x in fs if (t := thread_size(x["f"].text))],
                          "feature_cut_min": sum(x["f"].duration for x in fs)})
        # rule baseline on the same input, and its geometric cutting time per process
        est = estimate(after, s.material, stock=before)
        rule = {st.process: {"features": st.features, "clamps": st.clamps} for st in est.steps}
        rule_cut = {p: sum(f.cut_min for f in est.features if (f.kind == "hole") == (p == "drilling"))
                    for p in ("milling", "drilling")}
        out.append({
            "id": f"{s.id}_{k}", "sample": s.id, "material": int(s.material.startswith("Alu")),
            "welded": any(x.process == "welding" and x.nr < run[0].nr for x in s.steps),
            **graph, "face_type": face_type, "face_inst": face_inst, "face_dir": face_dir,
            "edge_same": edge_same, "counts": counts, "steps": steps,
            "rule_counts": rule, "rule_cut_min": rule_cut,
            "unlabelled_machined": int(sum(1 for x in feats if not (face_inst == feats.index(x)).any())),
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    ids = [x for x in a.only.split(",") if x]
    for d in sorted(p for p in a.root.iterdir() if (p / "plan.csv").exists()):
        if ids and d.name not in ids:
            continue
        for g in segment_graphs(d):
            (a.out / f"{g['id']}.pkl").write_bytes(pickle.dumps(g))
            n_mach = int((g["face_inst"] >= 0).sum())
            print(f"{g['id']}: {len(g['face_attr'])} faces ({n_mach} machined), {g['edge_index'].shape[1]} edges, "
                  f"{g['counts']}, features without faces: {g['unlabelled_machined']}")


if __name__ == "__main__":
    sys.exit(main())
