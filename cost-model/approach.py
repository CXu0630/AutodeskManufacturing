"""Approach directions of FabriCAD machining features, from consecutive substep geometry.

removed = previous state - current state. Faces of `removed` that do not touch the
current part are openings (where the tool enters); their outward normals are the
directions the feature can be machined from.

    python approach.py            # per-step table: clamps vs. direction counts
"""

from __future__ import annotations

import itertools
import sys
from functools import lru_cache

import cadquery as cq
from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepBndLib import BRepBndLib
from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf

from fabricad import SUBTRACTIVE, Sample, load_all

# CadQuery runs every boolean on OCC's thread pool (SetRunParallel). On macOS those threads have
# small stacks, and some curved-surface intersections overflow them: the process dies with SIGBUS,
# at random. Run booleans on the calling thread instead.
_cq_bool_op = cq.Shape._bool_op
cq.Shape._bool_op = lambda self, args, tools, op, parallel=False: _cq_bool_op(self, args, tools, op, parallel)

TOUCH_TOL = 1e-3   # mm, face point counts as on the current part
AXIS_TOL = 0.02    # snap a normal to an axis when dot > 1 - tol (within ~11 deg)


def bbox(shape: cq.Shape) -> cq.BoundBox:
    """Exact bounding box from the geometry. cq's BoundingBox() uses any triangulation on the
    shape, so it grows once the shape has been tessellated (e.g. by a previous estimate)."""
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape.wrapped, b, False, False)
    return cq.BoundBox(b)


def stock_shape(s: Sample) -> cq.Shape:
    if len(s.stock) == 3:  # box, centred on the origin, L x W x H along x, y, z
        return cq.Workplane().box(*s.stock).val()
    length, dia = s.stock  # cylinder along +z from z=0
    return cq.Workplane().circle(dia / 2).extrude(length).val()


@lru_cache(maxsize=None)
def _load(path: str) -> cq.Shape:
    return cq.importers.importStep(path).val()


def states(s: Sample):
    """Yield (step, feature, before, after) for every feature, in order."""
    prev = stock_shape(s)
    for step in s.steps:
        for f in step.features:
            cur = _load(str(s.substep_file(f.substep)))
            yield step, f, prev, cur
            prev = cur


def segments(s):
    """Yield (steps, before, after) per run of consecutive milling/drilling steps."""
    prev = stock_shape(s)
    run, start = [], prev
    for step in s.steps:
        if not step.features:
            continue  # delivery, inspection: no geometry change
        last = _load(str(s.substep_file(step.features[-1].substep)))
        if step.process in ("milling", "drilling"):
            if not run:
                start = prev
            run.append(step)
        else:
            if run:
                yield run, start, prev
            run = []
        prev = last
    if run:
        yield run, start, prev


def _point_on(face: cq.Face) -> cq.Vector:
    """A point inside the face, exactly on its surface.

    The centroid can fall in a hole (e.g. an annulus), so take the centroid of the
    largest mesh triangle and project it onto the surface: on curved faces the raw
    triangle centroid sits inside the chord, off the surface, and would look like
    an opening.
    """
    verts, tris = face.tessellate(0.1, 0.5)
    if tris:
        def area(t):
            a, b, c = (verts[i] for i in t)
            return (b - a).cross(c - a).Length
        a, b, c = (verts[i] for i in max(tris, key=area))
        p = (a + b + c) * (1 / 3)
    else:
        p = face.Center()
    proj = GeomAPI_ProjectPointOnSurf(p.toPnt(), BRep_Tool.Surface_s(face.wrapped))
    return cq.Vector(proj.NearestPoint()) if proj.NbPoints() else p


def _snap(n: cq.Vector) -> tuple[float, float, float]:
    for axis in itertools.product((-1, 0, 1), repeat=3):
        if sum(map(abs, axis)) == 1 and n.dot(cq.Vector(*axis)) > 1 - AXIS_TOL:
            return tuple(float(x) for x in axis)
    return tuple(round(x, 2) for x in n.toTuple())


def openings(before: cq.Shape, after: cq.Shape) -> dict[tuple[float, float, float], float]:
    """Open area [mm^2] of the removed volume per outward normal (snapped to axes when close)."""
    removed = before.cut(after)
    area: dict[tuple[float, float, float], float] = {}
    for face in removed.Faces():
        p = _point_on(face)
        if after.distance(cq.Vertex.makeVertex(*p.toTuple())) > TOUCH_TOL:
            d = _snap(face.normalAt(p))
            area[d] = area.get(d, 0.0) + face.Area()
    return area


def primary(opening_area: dict) -> tuple | None:
    """The direction with the largest open area (through hole: the counterbore side)."""
    return max(opening_area, key=opening_area.get) if opening_area else None


def min_cover(options: list[set]) -> int:
    """Fewest directions such that every feature has at least one of them."""
    options = [o for o in options if o]
    universe = set().union(*options) if options else set()
    for k in range(len(universe) + 1):
        for combo in itertools.combinations(universe, k):
            if all(o & set(combo) for o in options):
                return k
    return len(options)


def _fmt(d) -> str:
    return "".join("+-"[c < 0] + "xyz"[i] for i, c in enumerate(d) if c) or str(d)


def main():
    print("sample   step process   feats clamps | distinct_primary min_cover | per-feature openings, primary first")
    tally: dict[str, list[int]] = {}  # process -> [steps, clamps == distinct primary, clamps == min_cover]
    for s in load_all():
        per_step: dict[int, list] = {}
        for step, f, before, after in states(s):
            if step.process in SUBTRACTIVE - {"turning"}:
                per_step.setdefault(step.nr, []).append(openings(before, after))
        for step in s.steps:
            if step.nr not in per_step:
                continue
            opts = per_step[step.nr]
            # a feature with no detected opening counts as its own direction
            distinct = len({primary(o) or ("none", i) for i, o in enumerate(opts)})
            cover = min_cover([set(o) for o in opts])
            t = tally.setdefault(step.process, [0, 0, 0])
            t[0] += 1; t[1] += distinct == step.clamps; t[2] += cover == step.clamps
            short = [",".join(_fmt(d) for d in sorted(o, key=o.get, reverse=True)) for o in opts]
            print(f"{s.id} {step.nr:4d} {step.process:9s} {len(opts):5d} {step.clamps:6d} | {distinct:16d} {cover:9d} | {short}")
    for proc, (n, a, b) in tally.items():
        print(f"{proc:9s} {n} steps: clamps == distinct primary {a}/{n}, clamps == min_cover {b}/{n}")


if __name__ == "__main__":
    sys.exit(main())
