"""Synthetic training parts: box stock + FabriCAD-type machining features, labels known by construction.

    python synth.py OUT_DIR [--n 100] [--seed 0] [--workers 4] [--touch 0.1]

Writes the same graphs as dataset.py, so `train.py --data OUT_DIR` trains on them. Each part is
a box with milling features and holes cut from random faces. A feature's type, approach direction
and removed volume are known when it is cut; clamps per process = distinct directions; step price
from pricing.step_price with the tool FabriCAD would pick. See docs/synthetic-data.md.
"""

from __future__ import annotations

import argparse
import math
import pickle
import random
import sys
from multiprocessing import Pool
from pathlib import Path

import cadquery as cq
import numpy as np

from approach import TOUCH_TOL, _point_on
from dataset import brep_graph
from estimate import estimate
from pricing import (
    load_shop,
    removal_rate,
    removal_table,
    resolve_material,
    step_price,
    tool_size,
    tools,
)
from vocab import FEATURE_TYPES, direction_index

PAD = 1.0        # mm a tool solid extends past the stock surface (no coplanar booleans)
MARGIN = 5.0     # mm from a closed feature to the face edge
MIN_REMOVED = 1.0  # mm^3
CLEARANCE = 2.0  # mm between features that aren't allowed to touch
SIZES = [50, 100, 150, 200, 250, 300]  # FabriCAD preview box stock steps (also 20 mm plates)
DRILLS = [4, 7, 8, 9, 10, 11, 12, 14, 16, 20]
MATERIALS = ["steel", "aluminium"]
# normal -> in-face x direction; the face's v direction is normal x u
FACES = {(0, 0, 1): (1, 0, 0), (0, 0, -1): (1, 0, 0), (1, 0, 0): (0, 1, 0),
         (-1, 0, 0): (0, 1, 0), (0, 1, 0): (1, 0, 0), (0, -1, 0): (1, 0, 0)}
MILLING = ["rect_pocket", "rounded_pocket", "hex_pocket", "slot", "oring_groove", "rect_corner_step",
           "tri_corner_step", "rounded_corner_step", "through_shoulder", "through_slot_step",
           "through_shoulder_chamfer", "through_shoulder_chamfer2"]
HOLES = ["hole_fit", "hole_cbore", "hole_csk", "hole_cbore_thread", "hole_csk_thread"]


class Face:
    """A stock face: plane on the face, extents A (along u) and B (along v), thickness T (along -n)."""

    def __init__(self, n: tuple, dims: tuple):
        self.n, self.u = cq.Vector(*n), cq.Vector(*FACES[n])
        self.v = self.n.cross(self.u)
        ax = lambda w: max(range(3), key=lambda i: abs(w.toTuple()[i]))
        self.A, self.B, self.T = dims[ax(self.u)], dims[ax(self.v)], dims[ax(self.n)]
        self.o = self.n * (self.T / 2)
        self.dir = n

    def wp(self, lift: float = PAD) -> cq.Workplane:
        """Workplane just outside the face; extrude(-depth - lift) cuts depth into the stock."""
        return cq.Workplane(cq.Plane(origin=self.o + self.n * lift, xDir=self.u, normal=self.n))

    def side(self, ru: float) -> cq.Workplane:
        """Plane across the face at u = ru: x along v, y along n; extrude along u."""
        return cq.Workplane(cq.Plane(origin=self.o + self.u * ru, xDir=self.v, normal=self.u))


def _u(r, a, b):
    return r.uniform(a, b) if b > a else None


def milling_tool(r: random.Random, kind: str, f: Face):
    """(tool solid, width mm) for a milling feature on face f, or None if it doesn't fit."""
    A, B, T = f.A, f.B, f.T
    d = _u(r, 2, 0.6 * T)
    if d is None:
        return None
    cut = -(d + PAD)
    if kind in ("rect_pocket", "rounded_pocket", "hex_pocket", "slot", "oring_groove"):
        if kind == "rect_pocket":
            a, b = _u(r, 10, A - 2 * MARGIN), _u(r, 10, B - 2 * MARGIN)
        elif kind == "hex_pocket":
            a = b = _u(r, 8, min(A, B, 60) - 2 * MARGIN)
        elif kind == "oring_groove":
            a = b = _u(r, 16, min(A, B) - 2 * MARGIN)
        else:  # obround: slots narrow, rounded pockets wide
            w = _u(r, 6, min(25, B / 3)) if kind == "slot" else _u(r, 20, min(60, B - 2 * MARGIN))
            a = _u(r, (w or 0) + 4, A - 2 * MARGIN) if w else None
            b = w
        if a is None or b is None:
            return None
        cu = r.uniform(-(A - a) / 2 + MARGIN, (A - a) / 2 - MARGIN) if A - a > 2 * MARGIN else 0.0
        cv = r.uniform(-(B - b) / 2 + MARGIN, (B - b) / 2 - MARGIN) if B - b > 2 * MARGIN else 0.0
        wp = f.wp().center(cu, cv)
        if kind == "rect_pocket":
            return wp.rect(a, b).extrude(cut).val(), min(a, b)
        if kind == "hex_pocket":
            return wp.polygon(6, a).extrude(cut).val(), a * math.sqrt(3) / 2
        if kind == "oring_groove":
            w = r.uniform(3, a / 4)
            return wp.circle(a / 2).circle(a / 2 - w).extrude(cut).val(), w
        return wp.slot2D(a, b).extrude(cut).val(), b
    su, sv = r.choice((-1, 1)), r.choice((-1, 1))
    if kind in ("rect_corner_step", "tri_corner_step", "rounded_corner_step"):
        l1, l2 = _u(r, 10, 0.6 * A), _u(r, 10, 0.6 * B)
        if l1 is None or l2 is None:
            return None
        cu, cv = su * A / 2, sv * B / 2  # the corner
        wp = f.wp()
        if kind == "rect_corner_step":
            s = wp.center(cu - su * (l1 - PAD) / 2, cv - sv * (l2 - PAD) / 2).rect(l1 + PAD, l2 + PAD)
            return s.extrude(cut).val(), min(l1, l2)
        if kind == "tri_corner_step":
            pts = [(cu + su * PAD, cv + sv * PAD), (cu - su * l1, cv + sv * PAD), (cu + su * PAD, cv - sv * l2)]
            return wp.polyline(pts).close().extrude(cut).val(), min(l1, l2) / 2
        rad = min(l1, l2)
        return wp.center(cu, cv).circle(rad).extrude(cut).val(), rad
    # through features: run the full length of the face along u
    w = _u(r, 5, 0.5 * B)
    if w is None:
        return None
    if kind == "through_slot_step":
        cv = r.uniform(-(B - w) / 2 + MARGIN, (B - w) / 2 - MARGIN) if B - w > 2 * MARGIN else 0.0
        return f.wp().center(0, cv).rect(A + 2 * PAD, w).extrude(cut).val(), w
    e = sv * B / 2  # the edge the shoulder sits on
    if kind == "through_shoulder":
        return f.wp().center(0, e - sv * (w - PAD) / 2).rect(A + 2 * PAD, w + PAD).extrude(cut).val(), w
    # chamfered shoulders: profile in the (v, n) plane, extruded along u
    c = r.uniform(0.2, 0.8) * w  # how far the inclined wall leans
    if kind == "through_shoulder_chamfer":
        pts = [(e - sv * w, PAD), (e + sv * PAD, PAD), (e + sv * PAD, -d), (e - sv * (w - c), -d)]
    else:  # two-sided: an inclined groove inside the face
        cv = r.uniform(-(B - w) / 2 + MARGIN, (B - w) / 2 - MARGIN) if B - w > 2 * MARGIN else 0.0
        pts = [(cv - w / 2, PAD), (cv + w / 2, PAD), (cv + w / 2 - c / 2, -d), (cv - w / 2 + c / 2, -d)]
    prof = f.side(-A / 2 - PAD).polyline(pts).close()
    return prof.extrude(A + 2 * PAD).val(), w - c


def hole_tool(r: random.Random, kind: str, f: Face):
    """(tool solid, bore mm, thread mm or None) for a hole on face f."""
    dia = r.choice([x for x in DRILLS if x * 1.6 + 2 * MARGIN < min(f.A, f.B)] or [None])
    if dia is None:
        return None
    head = 1.6 * dia  # counterbore / countersink diameter (FabriCAD preview: 32 for Ø20)
    through = r.random() < 0.5 or f.T < 3 * dia
    depth = f.T + PAD if through else r.uniform(1.5 * dia, min(5 * dia, f.T - 3))
    cu = r.uniform(-f.A / 2 + head / 2 + MARGIN, f.A / 2 - head / 2 - MARGIN)
    cv = r.uniform(-f.B / 2 + head / 2 + MARGIN, f.B / 2 - head / 2 - MARGIN)
    top = f.o + f.u * cu + f.v * cv + f.n * PAD
    down = -f.n
    solid = cq.Solid.makeCylinder(dia / 2, depth + PAD, top, down)
    if kind.startswith("hole_cbore"):
        solid = solid.fuse(cq.Solid.makeCylinder(head / 2, PAD + r.uniform(0.6, 1.0) * dia, top, down))
    elif kind.startswith("hole_csk"):
        h = (head - dia) / 2  # 45 degrees
        solid = solid.fuse(cq.Solid.makeCylinder(head / 2, PAD, top, down),
                           cq.Solid.makeCone(head / 2, dia / 2, h, top + down * PAD, down))
    return solid, float(dia), float(dia) if kind.endswith("_thread") else None


def make_part(seed: int, shop: dict, touch: float = 0.1) -> dict | None:
    """One synthetic graph (dataset.py format), or None if the part came out invalid.

    touch: share of features allowed to touch earlier ones (they never overlap). Touching
    features merge into one removed region, which the rule estimator counts as one.
    """
    r = random.Random(seed)
    dims = tuple(float(r.choice(SIZES)) for _ in range(3))
    if r.random() < 0.1:
        dims = (dims[0], dims[1], 20.0)  # plate
    stock = cq.Solid.makeBox(*dims, cq.Vector(*(-x / 2 for x in dims)))
    material = r.choice(MATERIALS)
    mat = resolve_material(shop, material)["name"]
    plan = []  # (process, kind, n, removed solid, width/bore, thread)
    part = stock
    for process, kinds, lo, hi in (("milling", MILLING, 0, 7), ("drilling", HOLES, 0, 7)):
        k = r.randint(lo, hi)
        dirs = r.sample(list(FACES), r.randint(1, min(6, max(k, 1))))
        for _ in range(k):
            n = r.choice(dirs)
            kind = r.choice(kinds)
            made = (milling_tool(r, kind, Face(n, dims)) if process == "milling"
                    else hole_tool(r, kind, Face(n, dims)))
            if not made:
                continue
            tool, width = made[0], made[1]
            removed = part.intersect(tool)
            if removed.Volume() < MIN_REMOVED or any(removed.intersect(p[3]).Volume() > 1e-3 for p in plan):
                continue  # never overlap: each face then has one owner
            if r.random() >= touch and any(removed.distance(p[3]) < CLEARANCE for p in plan):
                continue
            new = part.cut(tool)
            if len(new.Solids()) != 1:
                continue
            part = new
            plan.append((process, kind, n, removed, width, made[2] if process == "drilling" else None))
    if not plan:
        return None

    graph, faces = brep_graph(part)
    face_type = np.zeros(len(faces), np.int64)
    face_inst = -np.ones(len(faces), np.int64)
    face_dir = -np.ones(len(faces), np.int64)
    for i, face in enumerate(faces):
        v = cq.Vertex.makeVertex(*_point_on(face).toTuple())
        for j, (_, kind, n, removed, _, _) in enumerate(plan):
            if removed.distance(v) < TOUCH_TOL:
                face_type[i], face_inst[i], face_dir[i] = FEATURE_TYPES.index(kind), j, direction_index(tuple(map(float, n)))
                break
    unlabelled = sum(1 for j in range(len(plan)) if not (face_inst == j).any())
    if unlabelled:
        return None  # a later cut erased a feature's faces
    a, b = graph["edge_index"]
    edge_same = ((face_inst[a] >= 0) & (face_inst[a] == face_inst[b])).astype(np.float32)

    counts, steps = {}, []
    for nr, process in enumerate(("milling", "drilling")):
        fs = [p for p in plan if p[0] == process]
        if not fs:
            continue
        clamps = len({p[2] for p in fs})
        cap = shop["costing"][process].get("max_tool_mm")
        table = removal_table(shop, process, mat)
        cut = sum(p[3].Volume() / removal_rate(table, tool_size(p[4], tools(shop, process), cap)) for p in fs)
        threads = [p[5] for p in fs if p[5]]
        price = step_price(process, len(fs), clamps, cut, shop, threads)
        counts[process] = {"features": len(fs), "clamps": clamps}
        steps.append({"process": process, "nr": nr, "cost": price["cost"], "duration": price["time_min"],
                      "clamps": clamps, "features": len(fs), "threads_mm": threads, "feature_cut_min": cut})
    est = estimate(part, material, stock=stock, shop=shop)
    rule = {st.process: {"features": st.features, "clamps": st.clamps} for st in est.steps}
    rule_cut = {p: sum(f.cut_min for f in est.features if (f.kind == "hole") == (p == "drilling"))
                for p in ("milling", "drilling")}
    return {"id": f"synth_{seed:07d}", "sample": f"synth_{seed:07d}", "material": MATERIALS.index(material),
            "welded": False, **graph, "face_type": face_type, "face_inst": face_inst, "face_dir": face_dir,
            "edge_same": edge_same, "counts": counts, "steps": steps, "rule_counts": rule,
            "rule_cut_min": rule_cut, "unlabelled_machined": 0, "stock_mm": dims}


def _job(args):
    seed, out, touch = args
    try:
        g = make_part(seed, load_shop(), touch)
    except Exception as e:  # noqa: BLE001 -- OCC raises assorted errors on failed booleans: skip the part
        return seed, f"error: {e}"
    if g is None:
        return seed, "rejected"
    (out / f"{g['id']}.pkl").write_bytes(pickle.dumps(g))
    return seed, f"{len(g['face_attr'])} faces, {g['counts']}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--n", type=int, default=100, help="parts to attempt")
    ap.add_argument("--seed", type=int, default=0, help="first seed; part i uses seed + i")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--touch", type=float, default=0.1, help="share of features allowed to touch others")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    jobs = [(a.seed + i, a.out, a.touch) for i in range(a.n)]
    ok = 0
    with Pool(a.workers) as pool:
        for seed, msg in pool.imap_unordered(_job, jobs):
            ok += not msg.startswith(("error", "rejected"))
            print(seed, msg, flush=True)
    print(f"{ok}/{a.n} parts written to {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
