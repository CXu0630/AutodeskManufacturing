"""Estimate machining operations and price of a CadQuery part (3-axis milling + drilling).

    estimate(part_shape, material="steel", stock=None, shop=None, threads_mm=None)

material: a shop profile material name, or an alias such as steel / aluminium (pricing.MATERIAL_TAGS).

Command line (CadQuery script -> JSON): predict.py --model rule.

Pipeline: stock (bounding box unless given) - part = removed volume, split into connected
regions. Each region is a hole (drilling) or a milling feature. Its openings give the
approach directions; clamps = distinct primary directions per process. Counts, volumes
and tool sizes go into the shop's step formulas (see docs/cost-model.md).

Not priced (listed in `not_priced`, price still shown for the rest): volume no straight tool
path from an opening reaches (undercuts: T-slots, dovetails, internal grooves), and parts that
look turned (mostly surfaces of revolution about one axis). With no recognised feature the
price is the floor: one setup and clamp (pricing.minimum_step).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape

from approach import TOUCH_TOL, _fmt, _point_on, _snap, bbox
from pricing import EXCLUDES, load_shop, minimum_step, removal_rate, removal_table, resolve_material, step_price, tool_size, tools

ANG_TOL = 1e-3   # |cross| of unit vectors for "parallel"
AXIS_TOL = 0.05  # mm, coaxial / on-axis
MIN_REGION_MM3 = 1.0  # boolean slivers below this are ignored
UNDERCUT_FRAC = 0.02  # region volume no opening sees straight on, above which it is an undercut
TURNED_FRAC = 0.5     # area share of one axis's revolved faces above which a part looks turned


@dataclass
class Feature:
    kind: str                  # "hole" or "milling"
    volume_mm3: float
    primary: str               # approach direction, e.g. "+z"
    directions: list[str]      # all openings, largest first
    width_mm: float            # hole: bore diameter; milling: narrowest lateral extent
    depth_mm: float            # extent along the primary direction
    tool_mm: float
    cut_min: float
    centroid: list[float]
    # Shop-quote tooling inputs (pricing.quote_tooling); the FabriCAD-convention price doesn't use them.
    opening_mm: float = 0.0    # narrowest opening the tool enters through (holes: the bore)
    corners_mm: list[float] = field(default_factory=list)  # radius of each inside corner along the approach (0: sharp)


@dataclass
class Step:
    process: str
    features: int
    clamps: int
    directions: list[str]
    cut_min: float
    time_min: float
    cost: float                # in the shop's currency
    breakdown: dict[str, float]
    minimum: bool = False      # the floor step (no feature recognised)


@dataclass
class Estimate:
    material: str
    stock_mm: list[float]
    removed_mm3: float
    steps: list[Step]
    total_time_min: float
    currency: str
    total_cost: float
    features: list[Feature]
    assumptions: list[str] = field(default_factory=list)
    not_priced: list[str] = field(default_factory=list)  # work the price leaves out, from the geometry
    excludes: list[str] = field(default_factory=lambda: list(EXCLUDES))  # always left out (convention)


# ---------- geometry ----------

def _openings(region: cq.Solid, part: cq.Shape) -> dict[tuple, float]:
    area: dict[tuple, float] = {}
    for f in region.Faces():
        p = _point_on(f)
        if part.distance(cq.Vertex.makeVertex(*p.toTuple())) > TOUCH_TOL:
            d = _snap(f.normalAt(p))
            area[d] = area.get(d, 0.0) + f.Area()
    return area


def _hidden_mm3(region: cq.Solid, part: cq.Shape) -> float | None:
    """Volume of the region that no opening sees straight on: each opening face swept into the
    region along its normal. A straight-in 3-axis tool can't reach what is left (an undercut).
    None when a boolean fails (OCC on some curved faces): unknown, so nothing is flagged."""
    span = bbox(region).DiagonalLength * 2
    try:
        prisms = [cq.Solid.extrudeLinear(f, f.normalAt(p) * -span) for f in region.Faces()
                  if part.distance(cq.Vertex.makeVertex(*(p := _point_on(f)).toTuple())) > TOUCH_TOL]
        return region.cut(*prisms).Volume() if prisms else None
    except Exception:
        return None


def _turned_axis(part: cq.Shape) -> cq.Vector | None:
    """The axis a part looks turned about: convex cylinders and cones coaxial with it make up
    most of the outer surface, and the largest one spans the bounding box across the axis."""
    groups: list[dict] = []
    for f in part.Faces():
        s = BRepAdaptor_Surface(f.wrapped)
        t = s.GetType()
        if t not in (GeomAbs_Cylinder, GeomAbs_Cone):
            continue
        ax = s.Cylinder().Axis() if t == GeomAbs_Cylinder else s.Cone().Axis()
        o, d = cq.Vector(ax.Location()), cq.Vector(ax.Direction()).normalized()
        p = _point_on(f)
        radial = (p - o) - d * (p - o).dot(d)
        if f.normalAt(p).dot(radial) <= 0:
            continue  # concave: holes and bores
        g = next((g for g in groups if _par(g["d"], d) and ((o - g["o"]).cross(g["d"])).Length < AXIS_TOL), None)
        if g is None:
            g = {"o": o, "d": d, "area": 0.0, "r": 0.0}
            groups.append(g)
        g["area"] += f.Area()
        g["r"] = max(g["r"], radial.Length)
    side = sum(f.Area() for f in part.Faces())
    bb = bbox(part)
    for g in groups:
        across = [ext for ext, ax in zip((bb.xlen, bb.ylen, bb.zlen), (g["d"].x, g["d"].y, g["d"].z)) if abs(ax) < 0.9]
        if g["area"] > TURNED_FRAC * side and across and min(across) >= 2 * g["r"] * 0.95:
            return g["d"]
    return None


def _par(a: cq.Vector, b: cq.Vector) -> bool:
    return a.normalized().cross(b.normalized()).Length < ANG_TOL


def _holes(part: cq.Shape) -> list[dict]:
    """Drilled holes in the part: coaxial groups of concave cylinders (and cones).

    A group is a hole if one of its cylinders wraps most of the way round and the
    axis runs through empty space (an O-ring groove's axis runs through material).
    Returns axis, axial range, bore (smallest cylinder diameter) and outer radius.
    """
    groups: list[dict] = []
    for f in part.Faces():
        s = BRepAdaptor_Surface(f.wrapped)
        t = s.GetType()
        if t not in (GeomAbs_Cylinder, GeomAbs_Cone):
            continue
        ax = s.Cylinder().Axis() if t == GeomAbs_Cylinder else s.Cone().Axis()
        o, d = cq.Vector(ax.Location()), cq.Vector(ax.Direction()).normalized()
        p = _point_on(f)
        radial = (p - o) - d * (p - o).dot(d)
        if f.normalAt(p).dot(radial) >= 0:
            continue  # convex (boss, turned outer surface)
        g = next((g for g in groups if _par(g["d"], d) and ((o - g["o"]).cross(g["d"])).Length < AXIS_TOL), None)
        if g is None:
            g = {"o": o, "d": d, "faces": [], "cyl": {}}
            groups.append(g)
        g["faces"].append(f)
        if t == GeomAbs_Cylinder:
            r = round(s.Cylinder().Radius(), 3)
            g["cyl"][r] = g["cyl"].get(r, 0.0) + f.Area()
    holes = []
    for g in groups:
        o, d = g["o"], g["d"]
        # split the axis into contiguous stretches: two holes on one axis (both ends of a shaft) are separate
        spans = []
        for f in g["faces"]:
            ts = [(cq.Vector(*v.toTuple()) - o).dot(d) for v in f.Vertices()]
            spans.append((min(ts), max(ts), f))
        spans.sort(key=lambda x: x[0])
        clusters: list[list] = []
        for sp in spans:
            if clusters and sp[0] <= max(x[1] for x in clusters[-1]) + 0.5:
                clusters[-1].append(sp)
            else:
                clusters.append([sp])
        for cl in clusters:
            faces = [f for _, _, f in cl]
            t0, t1 = min(x[0] for x in cl), max(x[1] for x in cl)
            cyl: dict[float, list] = {}
            for f in faces:
                s = BRepAdaptor_Surface(f.wrapped)
                if s.GetType() == GeomAbs_Cylinder:
                    cyl.setdefault(round(s.Cylinder().Radius(), 3), []).append(f)
            # a cylinder that wraps most of the way round (rounded slot ends are half cylinders)
            wraps = [r for r, fs in cyl.items()
                     if (h := max(_extent(f, d) for f in fs)) > 0 and sum(f.Area() for f in fs) / (r * h) > 0.6 * 2 * math.pi]
            if not wraps or t1 - t0 <= 0 or part.isInside(o + d * ((t0 + t1) / 2)):
                continue
            # one (t0, t1, r0, r1) segment per face: bore, counterbore, countersink cone, drill tip
            segs = []
            for f in faces:
                tr = [((p := cq.Vector(*v.toTuple()) - o).dot(d), (p.cross(d)).Length) for v in f.Vertices()]
                (ta, ra), (tb, rb) = min(tr), max(tr)
                if BRepAdaptor_Surface(f.wrapped).GetType() == GeomAbs_Cylinder:
                    ra = rb = BRepAdaptor_Surface(f.wrapped).Cylinder().Radius()
                if tb - ta > 1e-6:
                    segs.append((ta, tb, ra, rb))
            holes.append({"o": o, "d": d, "bore": 2 * min(wraps), "segs": segs})
    return holes


def _hole_solid(h: dict, pad: float = 0.01) -> cq.Shape:
    """The hole's own volume: a cylinder or cone frustum per face, fused."""
    parts = []
    for ta, tb, ra, rb in h["segs"]:
        base = h["o"] + h["d"] * (ta - pad)
        hgt = tb - ta + 2 * pad
        parts.append(cq.Solid.makeCylinder(ra + pad, hgt, base, h["d"]) if abs(ra - rb) < 1e-6
                     else cq.Solid.makeCone(ra + pad, rb + pad, hgt, base, h["d"]))
    out = parts[0]
    for p in parts[1:]:
        out = out.fuse(p)
    return out


def _extent(region: cq.Solid, d: cq.Vector) -> float:
    pts = [v.toTuple() for v in region.Vertices()] or [region.Center().toTuple()]
    vals = [cq.Vector(*p).dot(d) for p in pts]
    return max(vals) - min(vals)


def _opening_width(region: cq.Solid, part: cq.Shape, primary: tuple) -> float | None:
    """Narrowest extent, across the approach, of the region's openings facing `primary`: what a tool enters through
    (a closed T-slot's 8 mm neck, not its 20 mm groove). None if the region has no such opening."""
    faces = [f for f in region.Faces() if part.distance(cq.Vertex.makeVertex(*(p := _point_on(f)).toTuple())) > TOUCH_TOL
             and _snap(f.normalAt(p)) == primary]
    if not faces:
        return None
    bb = bbox(cq.Compound.makeCompound(faces))
    ax = max(range(3), key=lambda i: abs(primary[i])) if len(primary) == 3 else 2
    return min(d for i, d in enumerate([bb.xlen, bb.ylen, bb.zlen]) if i != ax)


def _corners(region: cq.Solid, part: cq.Shape, primary: tuple) -> list[float]:
    """Radius of each inside corner of a milled region that runs along the approach (0 = sharp): a cylindrical wall
    of the region about an axis parallel to the approach that bulges out of the region (a pocket's corner fillet,
    not an island), or a straight edge along the approach between two walls where the region is convex."""
    pv = cq.Vector(*primary)
    touches = lambda f: part.distance(cq.Vertex.makeVertex(*_point_on(f).toTuple())) <= TOUCH_TOL  # noqa: E731
    out: list[float] = []
    axes: list[tuple] = []
    for f in region.Faces():
        s = BRepAdaptor_Surface(f.wrapped)
        if s.GetType() != GeomAbs_Cylinder or not touches(f):
            continue
        ax = s.Cylinder().Axis()
        o, d = cq.Vector(ax.Location()), cq.Vector(ax.Direction())
        p = _point_on(f)
        radial = (p - o) - d * (p - o).dot(d)
        if not _par(d, pv) or f.normalAt(p).dot(radial) <= 0:
            continue   # not along the approach, or an island (concave for the region)
        key = (round(o.x, 2), round(o.y, 2), round(o.z, 2))
        if key not in axes:   # one corner per axis, however many faces it is split into
            axes.append(key)
            out.append(round(s.Cylinder().Radius(), 3))
    emap = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(region.wrapped, TopAbs_EDGE, TopAbs_FACE, emap)
    for i in range(1, emap.Extent() + 1):
        e = cq.Edge(emap.FindKey(i))
        if e.geomType() != "LINE" or not _par(e.tangentAt(0), pv):
            continue
        fs = [cq.Face(x) for x in emap.FindFromIndex(i)]
        if len(fs) != 2 or any(f.geomType() != "PLANE" or not touches(f) for f in fs):
            continue
        m = e.Center()
        n = fs[0].normalAt(m) + fs[1].normalAt(m)
        if n.Length > 1e-6 and region.isInside(m - n.normalized() * 0.05):
            out.append(0.0)   # convex edge of the region: a sharp inside corner of the part
    return out


def _lateral_width(region: cq.Solid, primary: tuple) -> float:
    """Narrowest bounding-box extent across the approach direction (axis-aligned)."""
    bb = bbox(region)
    dims = [bb.xlen, bb.ylen, bb.zlen]
    ax = max(range(3), key=lambda i: abs(primary[i])) if len(primary) == 3 else 2
    return min(d for i, d in enumerate(dims) if i != ax)


# ---------- pricing ----------

def _step(process: str, feats: list[Feature], shop: dict, threads_mm: list[float]) -> Step:
    dirs = sorted({f.primary for f in feats})
    r = step_price(process, len(feats), len(dirs), sum(f.cut_min for f in feats), shop, threads_mm)
    return Step(process, len(feats), len(dirs), dirs, r["cut_min"], r["time_min"], r["cost"], r["breakdown"])


def estimate(part: cq.Shape | cq.Workplane, material: str, stock: cq.Shape | None = None,
             shop: dict | None = None, threads_mm: list[float] | None = None) -> Estimate:
    """part: the finished part. stock: raw stock (default: the part's bounding box).
    threads_mm: nominal sizes of threaded holes (e.g. [10, 10] for two M10); others are plain."""
    if isinstance(part, cq.Workplane):
        part = cq.Compound.makeCompound(part.vals()) if len(part.vals()) > 1 else part.val()
    shop = shop or load_shop()
    mat = resolve_material(shop, material)["name"]
    assumptions = []
    if stock is None:
        bb = bbox(part)
        stock = cq.Solid.makeBox(bb.xlen, bb.ylen, bb.zlen, cq.Vector(bb.xmin, bb.ymin, bb.zmin))
        assumptions.append("stock = bounding box of the part")
    if not threads_mm:
        assumptions.append("no threaded holes (pass threads_mm); threads are not visible in the geometry")
    sbb = bbox(stock)
    not_priced = []
    if (ax := _turned_axis(part)) is not None:
        not_priced.append(f"looks like a turned part (axis {_fmt(_snap(ax))}): lathe operations are not priced; "
                          "priced as milling")

    feats: list[Feature] = []
    removed = stock.cut(part)
    holes = _holes(part)
    pieces = []  # (solid, hole or None); each bit of removed volume is claimed once
    rest = removed
    for h in holes:
        tool = _hole_solid(h)
        for sol in rest.intersect(tool).Solids():
            if sol.Volume() >= MIN_REGION_MM3:
                pieces.append((sol, h))
        rest = rest.cut(tool)
    pieces += [(sol, None) for sol in rest.Solids() if sol.Volume() >= MIN_REGION_MM3]

    for region, h in pieces:
        op = _openings(region, part)
        if not op:
            assumptions.append(f"region at {tuple(round(x, 1) for x in region.Center().toTuple())} has no opening; skipped")
            continue
        prim = max(op, key=op.get)
        if (hid := _hidden_mm3(region, part) or 0.0) > max(MIN_REGION_MM3, UNDERCUT_FRAC * region.Volume()):
            c = tuple(round(x, 1) for x in region.Center().toTuple())
            not_priced.append(f"undercut at {c}: {hid:.0f} mm3 no straight tool path reaches "
                              "(T-slot, dovetail or groove cutter, or a second operation); priced as straight-in")
        pv = cq.Vector(*prim)
        kind = "hole" if h else "milling"
        proc = "drilling" if h else "milling"
        width = h["bore"] if h else _lateral_width(region, prim)
        tool = tool_size(width, tools(shop, proc), shop["costing"][proc].get("max_tool_mm"))
        rate = removal_rate(removal_table(shop, proc, mat), tool)
        opening = width if h else min(width, _opening_width(region, part, prim) or width)
        feats.append(Feature(kind, round(region.Volume(), 1), _fmt(prim),
                             [_fmt(d) for d in sorted(op, key=op.get, reverse=True)],
                             round(width, 2), round(_extent(region, pv), 2), tool,
                             round(region.Volume() / rate, 4),
                             [round(x, 2) for x in region.Center().toTuple()],
                             round(opening, 2), [] if h else _corners(region, part, prim)))

    steps = []
    for process, kind in (("milling", "milling"), ("drilling", "hole")):
        fs = [f for f in feats if f.kind == kind]
        if fs:
            steps.append(_step(process, fs, shop, list(threads_mm or [])))
    if not steps:
        m = minimum_step(shop)
        steps.append(Step(m["process"], 0, 1, m["directions"], m["cut_min"], m["time_min"], m["cost"],
                          m["breakdown"], minimum=True))
        not_priced.append("no machined feature recognised: price is the minimum, one setup and clamp")
    return Estimate(mat, [round(sbb.xlen, 2), round(sbb.ylen, 2), round(sbb.zlen, 2)],
                    round(sum(f.volume_mm3 for f in feats), 1), steps,
                    round(sum(s.time_min for s in steps), 2), shop["costing"]["currency"], round(sum(s.cost for s in steps), 2),
                    feats, assumptions, not_priced)
