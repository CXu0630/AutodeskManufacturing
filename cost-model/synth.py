"""Synthetic training parts: box stock + FabriCAD-type machining features, labels known by construction.

    python synth.py OUT_DIR [--n 100] [--seed 0] [--workers 4] [--touch 0.1]
    python synth.py OUT_DIR --compare data/graphs/preview   # face make-up per type vs FabriCAD

Writes the same graphs as dataset.py, so `train.py --data OUT_DIR` trains on them. Each part is
a box with milling features and holes cut from random faces. A feature's type, approach direction
and removed volume are known when it is cut. Clamps follow FabriCAD's convention (fabricad_clamps);
step price from pricing.step_price with the tool FabriCAD would pick. See docs/synthetic-data.md.
"""

from __future__ import annotations

import argparse
import itertools
import math
import pickle
import random
import sys
from multiprocessing import Pool, TimeoutError
from pathlib import Path

import cadquery as cq
import numpy as np

from approach import TOUCH_TOL, _point_on, openings, primary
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
# Distributions measured on the FabriCAD preview (docs/synthetic-data.md, "Matching FabriCAD")
HAS_STEP = {"milling": 24 / 30, "drilling": 28 / 30}       # share of parts with the process
N_FEATURES = {"milling": {1: 6, 3: 2, 4: 4, 5: 6, 6: 4, 7: 2},  # features per step: weight
              "drilling": {1: 2, 2: 5, 3: 1, 4: 6, 5: 12, 6: 1, 7: 2}}
DRILL_DIRS = {1: 8, 2: 15, 3: 3, 4: 2}  # distinct drilling directions per step: weight
MILL_CLAMP_EXTRA = {-1: 2, 0: 7, 1: 7, 2: 2}  # milling clamps - distinct directions (2+ features)
TYPE_WEIGHT = {  # FabriCAD preview feature counts, +3 so rare types still appear
    "rect_pocket": 29, "slot": 18, "rounded_corner_step": 9, "oring_groove": 8, "through_slot_step": 7,
    "through_shoulder_chamfer2": 6, "tri_corner_step": 5, "rect_corner_step": 4, "rounded_pocket": 4,
    "through_shoulder_chamfer": 3, "through_shoulder": 2, "hex_pocket": 1,
    "hole_cbore_thread": 30, "hole_csk_thread": 30, "hole_cbore": 20, "hole_csk": 20, "hole_fit": 14}
TRIES = 10  # placement attempts per feature
# Turned parts (8 of 30 in the preview): a shaft, 1-2 axial holes in the ends, often one keyway
TURNED = 8 / 30
SHAFT_LENGTHS = [250, 300, 350, 400, 500]
SHAFT_DIAMETERS = [40, 50, 60, 70, 90]
TURNED_HAS_STEP = {"milling": 6 / 8, "drilling": 7 / 8}
TURNED_N_HOLES = {1: 1, 2: 6}
TURNED_HOLE_TYPES = {"hole_csk": 9, "hole_cbore": 4}
# hole depth / bore, from FabriCAD's descriptions ("Bohrung Ø10 x 50"): boxes 5-5.5, fit holes 1.7-5.5
HOLE_DEPTH = {"hole_cbore": (5.2, 5.5), "hole_csk": (4.5, 5.5), "hole_cbore_thread": (4.6, 5.0),
              "hole_csk_thread": (5.0, 5.0), "hole_fit": (1.7, 5.5)}
SHAFT_HOLE_DEPTH = (0.7, 1.1)
# share of through holes per type on boxes (FabriCAD preview: no bottom face). Plain counterbored and
# countersunk holes are always through (16/16, 11/11; the blind ones are in shaft ends); threaded are blind
HOLE_THROUGH = {"hole_cbore": 1.0, "hole_csk": 1.0, "hole_fit": 10 / 14}
CSK_LIP = (0.5, 1.0)  # mm of cylinder at the countersink diameter above the cone (FabriCAD: ~0.7-0.8)
POCKET_OPEN = {0: 2, 1: 8, 2: 5}  # rectangular pockets open on 0, 1 or 2 sides: weight (FabriCAD 2/8/5)
# normal -> in-face x direction; the face's v direction is normal x u
FACES = {(0, 0, 1): (1, 0, 0), (0, 0, -1): (1, 0, 0), (1, 0, 0): (0, 1, 0),
         (-1, 0, 0): (0, 1, 0), (0, 1, 0): (1, 0, 0), (0, -1, 0): (1, 0, 0)}
MILLING = ["rect_pocket", "rounded_pocket", "hex_pocket", "slot", "oring_groove", "rect_corner_step",
           "tri_corner_step", "rounded_corner_step", "through_shoulder", "through_slot_step",
           "through_shoulder_chamfer", "through_shoulder_chamfer2"]
HOLES = ["hole_fit", "hole_cbore", "hole_csk", "hole_cbore_thread", "hole_csk_thread"]


class Face:
    """A stock face: plane on the face, extents A (along u) and B (along v), thickness T (along -n)."""

    @classmethod
    def end(cls, top: bool, length: float, radius: float) -> Face:
        """An end face of a shaft along +z from z = 0 (holes there are centred on the axis)."""
        f = cls.__new__(cls)
        f.n, f.u = cq.Vector(0, 0, 1 if top else -1), cq.Vector(1, 0, 0)
        f.v = f.n.cross(f.u)
        f.A = f.B = 2 * radius
        f.T, f.o, f.dir = length, cq.Vector(0, 0, length if top else 0), (0, 0, 1 if top else -1)
        return f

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
            # most of FabriCAD's pockets run out of the face on one side (edge) or two (corner)
            sides = r.sample([("u", 1), ("u", -1), ("v", 1), ("v", -1)], 4)
            open_ = _pick(r, POCKET_OPEN)
            chosen = sides[:1] if open_ == 1 else [sides[0], next(x for x in sides if x[0] != sides[0][0])] if open_ else []
            for ax, sg in chosen:
                if ax == "u":
                    a += MARGIN + PAD
                    cu = sg * (A / 2 + PAD - a / 2)
                else:
                    b += MARGIN + PAD
                    cv = sg * (B / 2 + PAD - b / 2)
            return f.wp().center(cu, cv).rect(a, b).extrude(cut).val(), min(a, b)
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


def hole_tool(r: random.Random, kind: str, f: Face, centred: bool = False, ratio: tuple | None = None):
    """(tool solid, bore mm, thread mm or None) for a hole on face f.

    Depth = ratio x bore, FabriCAD's per type unless given (shaft holes: 0.7-1.1); a hole at least
    as deep as the part is through. centred: on the face centre (shaft ends).
    """
    dia = r.choice([x for x in DRILLS if x * 1.6 + 2 * MARGIN < min(f.A, f.B)] or [None])
    if dia is None:
        return None
    head = 1.6 * dia  # counterbore / countersink diameter (FabriCAD preview: 32 for Ø20)
    depth = r.uniform(*(ratio or HOLE_DEPTH[kind])) * dia
    if (ratio is None and r.random() < HOLE_THROUGH.get(kind, 0.0)) or depth >= f.T - 3:
        depth = f.T + PAD  # through
    cu = 0.0 if centred else r.uniform(-f.A / 2 + head / 2 + MARGIN, f.A / 2 - head / 2 - MARGIN)
    cv = 0.0 if centred else r.uniform(-f.B / 2 + head / 2 + MARGIN, f.B / 2 - head / 2 - MARGIN)
    top = f.o + f.u * cu + f.v * cv + f.n * PAD
    down = -f.n
    solid = cq.Solid.makeCylinder(dia / 2, depth + PAD, top, down)
    if kind.startswith("hole_cbore"):
        solid = solid.fuse(cq.Solid.makeCylinder(head / 2, PAD + r.uniform(0.6, 1.0) * dia, top, down))
    elif kind.startswith("hole_csk"):
        h = (head - dia) / 2  # 45 degrees
        lip = r.uniform(*CSK_LIP)  # FabriCAD's countersinks start with a short cylinder
        solid = solid.fuse(cq.Solid.makeCylinder(head / 2, PAD + lip, top, down),
                           cq.Solid.makeCone(head / 2, dia / 2, h, top + down * (PAD + lip), down))
    return solid, float(dia), float(dia) if kind.endswith("_thread") else None


def turned_stock(r: random.Random):
    """A stepped shaft along +z from z = 0, as FabriCAD's turning leaves it.

    Returns (solid, segments [(z0, z1, radius)], length, stock diameter).
    """
    L, D = float(r.choice(SHAFT_LENGTHS)), float(r.choice(SHAFT_DIAMETERS))
    n = r.randint(3, 6)
    cuts = sorted(r.uniform(20, L - 20) for _ in range(n - 1))
    zs = [0.0, *cuts, L]
    radii = [r.uniform(0.35, 0.95) * D / 2 for _ in range(n)]
    radii[r.randrange(n)] = r.uniform(0.9, 0.97) * D / 2  # one section close to the stock
    pts, segs = [(0.0, 0.0)], []
    for i, rad in enumerate(radii):
        z0, z1 = zs[i], zs[i + 1]
        # cone from the last radius: a short chamfer-like step or a long taper, as in FabriCAD
        taper = 0.0 if not i or r.random() < 0.5 else (r.uniform(2, min(10, (z1 - z0) / 3)) if r.random() < 0.5
                                                       else r.uniform(0.3, 0.8) * (z1 - z0))
        pts += [(rad, z0 + taper), (rad, z1)] if taper else [(rad, z0), (rad, z1)]
        segs.append((z0 + taper, z1, rad))
    pts.append((0.0, L))
    clean = [pts[0]] + [q for a, q in itertools.pairwise(pts) if q != a]
    solid = cq.Workplane("XZ").polyline(clean).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()
    return solid, segs, L, D


def keyway_tool(r: random.Random, segs: list, D: float):
    """(tool solid, width) for a keyway slot milled from +x into one shaft section, or None."""
    w = r.uniform(0.12, 0.2) * D + 3
    fits = [(z0, z1, rad) for z0, z1, rad in segs if z1 - z0 > 2 * w + 2 * MARGIN and rad > w]
    if not fits:
        return None
    z0, z1, rad = r.choice(fits)
    length = r.uniform(2 * w, min(80.0, z1 - z0 - 2 * MARGIN))
    zc = r.uniform(z0 + MARGIN + length / 2, z1 - MARGIN - length / 2)
    depth = r.uniform(0.1, 0.2) * D
    plane = cq.Plane(origin=(rad + PAD, 0, zc), xDir=(0, 0, 1), normal=(1, 0, 0))
    return cq.Workplane(plane).slot2D(length, w).extrude(-(depth + PAD)).val(), w


def _pick(r: random.Random, weights: dict):
    keys = list(weights)
    return r.choices(keys, [weights[k] for k in keys])[0]


def fabricad_clamps(process: str, n_features: int, n_dirs: int, r: random.Random) -> int:
    """FabriCAD's clamp count: drilling one per direction; milling directions plus a habit offset."""
    if process == "drilling" or n_features < 2:
        return n_dirs
    return max(1, min(n_features, n_dirs + _pick(r, MILL_CLAMP_EXTRA)))


def make_part(seed: int, shop: dict, touch: float = 0.1, turned_share: float = TURNED) -> dict | None:
    """One synthetic graph (dataset.py format), or None if the part came out invalid.

    touch: share of features allowed to touch earlier ones (they never overlap). Touching
    features merge into one removed region, which the rule estimator counts as one.
    turned_share: share of parts that are turned shafts instead of boxes. The stock passed to
    the labels and the rule baseline is then the turned shaft, as in dataset.py.
    """
    r = random.Random(seed)
    turned = r.random() < turned_share
    if turned:
        stock, segs, L, D = turned_stock(r)
        dims = (L, D)
        has = TURNED_HAS_STEP
    else:
        dims = tuple(float(r.choice(SIZES)) for _ in range(3))
        if r.random() < 0.1:
            dims = (dims[0], dims[1], 20.0)  # plate
        stock = cq.Solid.makeBox(*dims, cq.Vector(*(-x / 2 for x in dims)))
        has = HAS_STEP
    material = r.choice(MATERIALS)
    mat = resolve_material(shop, material)["name"]
    plan = []  # (process, kind, direction, removed solid, width/bore, thread)
    part = stock
    procs = [p for p in ("milling", "drilling") if r.random() < has[p]] or [r.choice(("milling", "drilling"))]
    for process in procs:
        if turned and process == "milling":
            kinds, k, dirs = {"slot": 1}, 1, [(1, 0, 0)]
        elif turned:
            kinds, k = TURNED_HOLE_TYPES, _pick(r, TURNED_N_HOLES)
            dirs = [(0, 0, 1), (0, 0, -1)] if k == 2 else [r.choice([(0, 0, 1), (0, 0, -1)])]
        else:
            kinds = {k: TYPE_WEIGHT[k] + 3 for k in (MILLING if process == "milling" else HOLES)}
            k = _pick(r, N_FEATURES[process])
            # milling features land on any face (FabriCAD spreads them); holes share a few faces
            dirs = list(FACES) if process == "milling" else r.sample(list(FACES), min(k, _pick(r, DRILL_DIRS)))
        unused = list(dirs) if process == "drilling" else []
        for _ in range(k):
            for _ in range(TRIES):
                n = unused[0] if unused else r.choice(dirs)  # every chosen drilling face gets a hole
                kind = _pick(r, kinds)
                if turned:
                    end = Face.end(n[2] > 0, L, segs[-1][2] if n[2] > 0 else segs[0][2])
                    made = keyway_tool(r, segs, D) if process == "milling" else hole_tool(r, kind, end, centred=True, ratio=SHAFT_HOLE_DEPTH)
                else:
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
                # label the direction as dataset.py labels FabriCAD's: the largest opening, not the
                # entry face (they differ for corner steps and edge shoulders, open on 2-3 sides)
                d = primary(openings(part, new))
                part = new
                plan.append((process, kind, d, removed, width, made[2] if process == "drilling" else None))
                if n in unused:
                    unused.remove(n)
                break
    if not plan:
        return None

    graph, faces = brep_graph(part)
    face_type = np.zeros(len(faces), np.int64)
    face_inst = -np.ones(len(faces), np.int64)
    face_dir = -np.ones(len(faces), np.int64)
    for i, face in enumerate(faces):
        v = cq.Vertex.makeVertex(*_point_on(face).toTuple())
        for j, (_, kind, d, removed, _, _) in enumerate(plan):
            if removed.distance(v) < TOUCH_TOL:
                face_type[i], face_inst[i], face_dir[i] = FEATURE_TYPES.index(kind), j, direction_index(d)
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
        clamps = fabricad_clamps(process, len(fs), len({p[2] for p in fs}), r)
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
            "rule_cut_min": rule_cut, "unlabelled_machined": 0, "stock_mm": dims,
            "turned": turned}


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
    ap.add_argument("--timeout", type=float, default=300, help="seconds to wait for a part before counting it lost")
    ap.add_argument("--compare", type=Path, metavar="FABRICAD_GRAPHS",
                    help="don't generate: compare OUT_DIR's face make-up per type with these graphs")
    a = ap.parse_args(argv)
    if a.compare:
        return compare(a.out, a.compare)
    a.out.mkdir(parents=True, exist_ok=True)
    ok = lost = 0
    # OCC can crash a worker outright (stack overflow in surface intersection): the pool replaces
    # the worker but never returns that task, so each result gets a timeout instead of imap.
    with Pool(a.workers, maxtasksperchild=20) as pool:  # fresh workers: OCC state builds up
        pending = [(a.seed + i, pool.apply_async(_job, ((a.seed + i, a.out, a.touch),))) for i in range(a.n)]
        for seed, res in pending:
            try:
                _, msg = res.get(timeout=a.timeout)
            except TimeoutError:
                msg, lost = "lost: worker crashed or timed out", lost + 1
            ok += not msg.startswith(("error", "rejected", "lost"))
            print(seed, msg, flush=True)
    print(f"{ok}/{a.n} parts written to {a.out} ({lost} lost)", file=sys.stderr)



def face_signatures(paths: list[Path], limit: int = 0) -> dict:
    """{feature type: Counter of face make-ups, e.g. 'cone1 cyl2 plane1'} over graphs, welded skipped."""
    from collections import Counter, defaultdict

    surf = ["plane", "cyl", "cone", "sphere", "torus", "other"]
    out = defaultdict(Counter)
    for p in paths[:limit or None]:
        g = pickle.loads(p.read_bytes())
        if g.get("welded"):
            continue
        for j in set(g["face_inst"][g["face_inst"] >= 0].tolist()):
            fs = np.where(g["face_inst"] == j)[0]
            kinds = Counter(surf[int(np.argmax(g["face_attr"][i][:6]))] for i in fs)
            out[FEATURE_TYPES[g["face_type"][fs[0]]]][" ".join(f"{k}{v}" for k, v in sorted(kinds.items()))] += 1
    return out


def compare(synth_dir: Path, fabricad_dir: Path, limit: int = 600):
    """Print each feature type's face make-up, FabriCAD vs generated: the check that catches template errors."""
    fab = face_signatures(sorted(fabricad_dir.glob("*.pkl")))
    syn = face_signatures(sorted(synth_dir.glob("*.pkl")), limit)
    for t in FEATURE_TYPES[1:]:
        if t in fab or t in syn:
            share = lambda c: {k: f"{v / sum(c.values()):.0%}" for k, v in c.most_common(3)}
            print(f"{t:26s} FabriCAD {share(fab[t]) if fab[t] else '-'}\n{'':26s} synth    {share(syn[t]) if syn[t] else '-'}")


if __name__ == "__main__":
    main()
