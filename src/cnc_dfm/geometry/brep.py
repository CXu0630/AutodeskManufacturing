"""B-rep queries used by the recognizers: face geometry, edge convexity, point classification, rays, distance.

All lengths in mm. Face indices are positions in `Model.faces` and are valid for this run only.
"""

import math
from functools import cached_property

import cadquery as cq
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepGProp import BRepGProp_Face
from OCP.BRepTools import BRepTools
from OCP.GeomAbs import (
    GeomAbs_Cone,
    GeomAbs_Cylinder,
    GeomAbs_Line,
    GeomAbs_Plane,
    GeomAbs_Sphere,
    GeomAbs_Torus,
)
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt, gp_Pnt2d, gp_Vec
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_IN, TopAbs_ON, TopAbs_REVERSED
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape

TOL = 1e-6
ANG_TOL = 1e-3  # radians; ~0.06 deg: "parallel" / "perpendicular"
SMOOTH = 0.01  # |convexity| below this = tangent (smooth) edge

PRINCIPAL = {
    "+X": (1, 0, 0),
    "-X": (-1, 0, 0),
    "+Y": (0, 1, 0),
    "-Y": (0, -1, 0),
    "+Z": (0, 0, 1),
    "-Z": (0, 0, -1),
}


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def add(a, b, k=1.0):
    return tuple(x + k * y for x, y in zip(a, b))


def norm(a):
    return math.sqrt(dot(a, a))


def unit(a):
    n = norm(a)
    return tuple(x / n for x in a)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def parallel(a, b, tol=ANG_TOL):
    return abs(abs(dot(unit(a), unit(b))) - 1) < tol * tol / 2 + 1e-9 or norm(cross(unit(a), unit(b))) < tol


def principal_name(d):
    """'+Z' etc. if d is along a principal axis, else None."""
    for name, v in PRINCIPAL.items():
        if dot(unit(d), v) > 1 - 1e-6:
            return name
    return None


def direction_value(d):
    return principal_name(d) or [round(x, 6) for x in unit(d)]


def r3(p):
    return [round(x, 3) + 0.0 for x in p]


class Face:
    """One B-rep face with its analytic data."""

    def __init__(self, index, topo, model):
        self.index, self.topo, self.model = index, topo, model
        self.cq = cq.Face(topo)
        ad = BRepAdaptor_Surface(topo)
        self.kind = {
            GeomAbs_Plane: "plane",
            GeomAbs_Cylinder: "cylinder",
            GeomAbs_Cone: "cone",
            GeomAbs_Torus: "torus",
            GeomAbs_Sphere: "sphere",
        }.get(ad.GetType(), "freeform")
        self.reversed = topo.Orientation() == TopAbs_REVERSED
        self.area = self.cq.Area()
        self.umin, self.umax, self.vmin, self.vmax = BRepTools.UVBounds_s(topo)
        self.axis_point = self.axis = self.radius = self.semi_angle = None
        if self.kind == "cylinder":
            c = ad.Cylinder()
            self.radius = c.Radius()
        elif self.kind == "cone":
            c = ad.Cone()
            self.semi_angle = c.SemiAngle()
        elif self.kind == "torus":
            c = ad.Torus()
            self.radius = c.MinorRadius()
            self.major_radius = c.MajorRadius()
        elif self.kind == "plane":
            c = ad.Plane()
        if self.kind in ("cylinder", "cone", "torus", "plane"):
            ax = c.Axis()
            self.axis = (ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z())
            self.axis_point = (ax.Location().X(), ax.Location().Y(), ax.Location().Z())
        self.center = tuple(self.cq.Center().toTuple())

    def point_normal(self, u, v):
        p, n = gp_Pnt(), gp_Vec()
        BRepGProp_Face(self.topo).Normal(u, v, p, n)
        m = n.Magnitude() or 1.0
        return (p.X(), p.Y(), p.Z()), (n.X() / m, n.Y() / m, n.Z() / m)

    @cached_property
    def normal(self):
        """Outward normal at the UV centre (exact for planes)."""
        return self.point_normal((self.umin + self.umax) / 2, (self.vmin + self.vmax) / 2)[1]

    @cached_property
    def arc_deg(self):
        """Angular span of a cylinder / torus face around its axis (u is the angle)."""
        return math.degrees(self.umax - self.umin)

    @cached_property
    def concave(self):
        """Curved faces: outward normal points toward the axis (material outside the radius, e.g. holes, inside fillets)."""
        if self.kind not in ("cylinder", "cone", "torus"):
            return False
        p, n = self.point_normal((self.umin + self.umax) / 2, (self.vmin + self.vmax) / 2)
        a = unit(self.axis)
        rel = sub(p, self.axis_point)
        radial = sub(rel, tuple(dot(rel, a) * x for x in a))
        return dot(n, radial) < 0

    def samples(self, n=3):
        """Interior points of the face with outward normals (n × n UV grid, kept if inside the trimmed face)."""
        out = []
        for i in range(n):
            for j in range(n):
                u = self.umin + (self.umax - self.umin) * (i + 0.5) / n
                v = self.vmin + (self.vmax - self.vmin) * (j + 0.5) / n
                if BRepClass_FaceClassifier(self.topo, gp_Pnt2d(u, v), 1e-7).State() == TopAbs_IN:
                    out.append(self.point_normal(u, v))
        return out or [self.point_normal((self.umin + self.umax) / 2, (self.vmin + self.vmax) / 2)]

    def axial_range(self):
        """(min, max) of the face's vertices projected on its axis."""
        a = unit(self.axis)
        ts = [dot(sub(v.toTuple(), self.axis_point), a) for v in self.cq.Vertices()] or [0.0]
        if self.kind == "cylinder" and self.vmax - self.vmin < 1e6:
            ts += [self.vmin, self.vmax]
        return min(ts), max(ts)


class Model:
    """A single solid (or compound) with cached topology."""

    def __init__(self, shape: cq.Shape):
        self.shape = shape
        self.topo = shape.wrapped
        self.faces = [Face(i, TopoDS.Face_s(f.wrapped), self) for i, f in enumerate(shape.Faces())]
        self._face_index = {}
        for f in self.faces:
            self._face_index.setdefault(f.topo.HashCode(1 << 30), []).append(f)
        bb = shape.BoundingBox()
        self.bbox_min, self.bbox_max = (bb.xmin, bb.ymin, bb.zmin), (bb.xmax, bb.ymax, bb.zmax)
        self.size = (bb.xlen, bb.ylen, bb.zlen)
        self.scale = max(self.size) or 1.0
        self._classifier = BRepClass3d_SolidClassifier(self.topo)
        self._rays = IntCurvesFace_ShapeIntersector()
        self._rays.Load(self.topo, 1e-7)

    def face_of(self, topo):
        for f in self._face_index.get(topo.HashCode(1 << 30), []):
            if f.topo.IsSame(topo):
                return f
        raise KeyError("face not in model")

    @cached_property
    def edges(self):
        """[(edge, face_a, face_b, convexity)]; convexity > 0 concave, < 0 convex, ~0 smooth."""
        m = TopTools_IndexedDataMapOfShapeListOfShape()
        TopExp.MapShapesAndAncestors_s(self.topo, TopAbs_EDGE, TopAbs_FACE, m)
        out = []
        for i in range(1, m.Extent() + 1):
            edge = TopoDS.Edge_s(m.FindKey(i))
            faces = []
            for f in m.FindFromIndex(i):
                face = self.face_of(TopoDS.Face_s(f))
                if face not in faces:
                    faces.append(face)
            if len(faces) == 2 and not BRep_Tool.Degenerated_s(edge):
                out.append((edge, faces[0], faces[1], _convexity(edge, faces[0], faces[1])))
        return out

    @cached_property
    def neighbours(self):
        """face index -> {neighbour index: max |convexity| sign-kept}"""
        nb = {f.index: {} for f in self.faces}
        for _, a, b, c in self.edges:
            for x, y in ((a, b), (b, a)):
                prev = nb[x.index].get(y.index)
                nb[x.index][y.index] = c if prev is None or abs(c) > abs(prev) else prev
        return nb

    def inside(self, p, tol=1e-6) -> bool:
        self._classifier.Perform(gp_Pnt(*p), tol)
        return self._classifier.State() == TopAbs_IN

    def on_or_inside(self, p, tol=1e-4) -> bool:
        self._classifier.Perform(gp_Pnt(*p), tol)
        return self._classifier.State() in (TopAbs_IN, TopAbs_ON)

    def ray_free(self, p, d, start=None) -> bool:
        """True if the ray from p along d leaves the part without hitting material."""
        start = start if start is not None else 1e-4 * self.scale
        self._rays.Perform(gp_Lin(gp_Pnt(*p), gp_Dir(*d)), start, 1e9)
        return self._rays.NbPnt() == 0

    def distance(self, a, b) -> float:
        return BRepExtrema_DistShapeShape(a, b).Value()


def _oriented_in(face_topo, edge):
    ex = TopExp_Explorer(face_topo, TopAbs_EDGE)
    while ex.More():
        if ex.Current().IsSame(edge):
            return ex.Current()
        ex.Next()
    return edge


def _normal_on_edge(face, edge, t):
    c2d = BRep_Tool.CurveOnSurface_s(edge, face.topo, 0.0, 0.0)
    uv = c2d.Value(t)
    return face.point_normal(uv.X(), uv.Y())[1]


def _convexity(edge, fa, fb) -> float:
    """d_a · n_b, where d_a = n_a × t points from the edge into face a. > 0 concave, < 0 convex."""
    c = BRepAdaptor_Curve(edge)
    t = (c.FirstParameter() + c.LastParameter()) / 2
    p, tan = gp_Pnt(), gp_Vec()
    c.D1(t, p, tan)
    if tan.Magnitude() < 1e-12:
        return 0.0
    if _oriented_in(fa.topo, edge).Orientation() == TopAbs_REVERSED:
        tan.Reverse()
    tv = unit((tan.X(), tan.Y(), tan.Z()))
    try:
        na, nb = _normal_on_edge(fa, edge, t), _normal_on_edge(fb, edge, t)
    except Exception:  # noqa: BLE001 - no p-curve on a face (rare); treat as unknown / smooth
        return 0.0
    return dot(unit(cross(na, tv)), nb)


def edge_midpoint(edge):
    c = BRepAdaptor_Curve(edge)
    p = c.Value((c.FirstParameter() + c.LastParameter()) / 2)
    return (p.X(), p.Y(), p.Z())


def edge_direction(edge):
    """Unit tangent of a straight edge, else None."""
    c = BRepAdaptor_Curve(edge)
    if c.GetType() != GeomAbs_Line:
        return None
    d = c.Line().Direction()
    return (d.X(), d.Y(), d.Z())
