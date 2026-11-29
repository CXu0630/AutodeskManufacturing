"""Geometry tools for the designer: build a candidate, draw it, cut it, measure it.

Every candidate is built by the validator's own loader (a separate `python -I` process with a timeout), so model
code proposed by the LLM never runs inside this process, and what the designer sees is what the validator will see.
Drawings are matplotlib PNGs: orthographic views with visible edges solid and hidden edges dashed, as on a drawing.
"""

from __future__ import annotations

import io
import math
import tempfile
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import cadquery as cq
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from cnc_dfm.geometry import loader
from matplotlib.collections import LineCollection, PolyCollection
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_IN


def build(source: str, entrypoint: str, parameters: dict, timeout_s: int = 120) -> cq.Shape:
    """Build a model from source with the validator's loader. Raises loader.ModelError on failure."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "candidate.py"
        path.write_text(source, encoding="utf-8")
        shape, _, _ = loader.load(
            {"path": str(path), "entrypoint": entrypoint, "parameters": parameters, "units": "mm"}, timeout_s
        )
    return shape


def stats(shape: cq.Shape) -> dict:
    bb = shape.BoundingBox()
    return {
        "valid": shape.isValid(),
        "solids": len(shape.Solids()),
        "faces": len(shape.Faces()),
        "volume_mm3": round(shape.Volume(), 3),
        "bbox_min_mm": [round(bb.xmin, 3), round(bb.ymin, 3), round(bb.zmin, 3)],
        "bbox_max_mm": [round(bb.xmax, 3), round(bb.ymax, 3), round(bb.zmax, 3)],
        "size_mm": [round(bb.xlen, 3), round(bb.ylen, 3), round(bb.zlen, 3)],
    }


# --- ray casting ---------------------------------------------------------------------------------------------


class Rays:
    """Line/shape intersections and inside tests, loaded once per shape."""

    def __init__(self, shape: cq.Shape, tol: float = 1e-6):
        self.shape = shape
        self._x = IntCurvesFace_ShapeIntersector()
        self._x.Load(shape.wrapped, tol)

    def hits(self, origin, direction, tmin=-1e9, tmax=1e9) -> list[float]:
        line = gp_Lin(gp_Pnt(*map(float, origin)), gp_Dir(*map(float, direction)))
        self._x.Perform(line, tmin, tmax)
        return sorted(self._x.WParameter(i) for i in range(1, self._x.NbPnt() + 1))

    def inside(self, point) -> bool:
        c = BRepClass3d_SolidClassifier(self.shape.wrapped, gp_Pnt(*map(float, point)), 1e-6)
        return c.State() == TopAbs_IN

    def segments(self, point, direction) -> list[dict]:
        """Material intervals along the full line through `point`: where the line is inside the part."""
        d = np.asarray(direction, float)
        d = d / np.linalg.norm(d)
        p = np.asarray(point, float)
        ts = _dedupe(self.hits(p, d))
        out = []
        for a, b in pairwise(ts):
            if b - a > 1e-6 and self.inside(p + d * (a + b) / 2):
                out.append({"from_mm": _r3(p + d * a), "to_mm": _r3(p + d * b), "length_mm": round(b - a, 4),
                            "t_from": round(a, 4), "t_to": round(b, 4)})
        return out


def _dedupe(ts, eps=1e-7):
    out = []
    for t in ts:
        if not out or t - out[-1] > eps:
            out.append(t)
    return out


def _r3(v):
    return [round(float(x), 4) for x in v]


# --- views ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class View:
    name: str
    toward_viewer: tuple  # w: unit vector from the part toward the viewer
    up: tuple  # world vector that points up in the picture
    axes: tuple | None  # (horizontal world axis label, vertical label) for orthographic views; None for pictorial

    def basis(self):
        w = np.asarray(self.toward_viewer, float)
        w /= np.linalg.norm(w)
        v = np.asarray(self.up, float)
        v = v - v.dot(w) * w
        v /= np.linalg.norm(v)
        return np.cross(v, w), v, w  # u (right), v (up), w (toward viewer)


VIEWS = {
    "top": View("top (looking down -Z)", (0, 0, 1), (0, 1, 0), ("X", "Y")),
    "bottom": View("bottom (looking up +Z)", (0, 0, -1), (0, -1, 0), ("X", "-Y")),
    "front": View("front (looking along +Y)", (0, -1, 0), (0, 0, 1), ("X", "Z")),
    "back": View("back (looking along -Y)", (0, 1, 0), (0, 0, 1), ("-X", "Z")),
    "right": View("right (looking along -X)", (1, 0, 0), (0, 0, 1), ("Y", "Z")),
    "left": View("left (looking along +X)", (-1, 0, 0), (0, 0, 1), ("-Y", "Z")),
    "iso": View("isometric (from +X -Y +Z)", (1, -1, 1), (0, 0, 1), None),
    "iso_back": View("isometric (from -X +Y +Z)", (-1, 1, 1), (0, 0, 1), None),
}


def _edge_polylines(shape: cq.Shape) -> list[np.ndarray]:
    out = []
    for e in shape.Edges():
        n = 6 if e.geomType() == "LINE" else 24
        out.append(np.array([tuple(p) for p in e.positions(np.linspace(0, 1, n))]))
    return out


def _tessellate(shape: cq.Shape, size: float):
    verts, tris = shape.tessellate(max(size * 2e-3, 0.01), 0.3)
    v = np.array([tuple(p) for p in verts])
    t = np.array(tris, dtype=int)
    return v, t


def _raster(tri: np.ndarray, u, v, w, res: int = 700):
    """Z-buffered shaded image of triangles (n, 3, 3) seen along -w. Nearer surfaces are lighter.

    Returns (RGBA array, imshow extent). Background is transparent.
    """
    pu, pv, pd = tri @ u, tri @ v, tri @ w  # (n, 3) each
    umin, umax, vmin, vmax = pu.min(), pu.max(), pv.min(), pv.max()
    scale = (res - 1) / max(umax - umin, vmax - vmin, 1e-9)
    W, H = int((umax - umin) * scale) + 2, int((vmax - vmin) * scale) + 2
    x, y = (pu - umin) * scale, (pv - vmin) * scale

    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    norm = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.divide(normals, norm, out=np.zeros_like(normals), where=norm > 0)
    light = w + 0.35 * v + 0.2 * u
    light /= np.linalg.norm(light)
    lambert = 0.35 + 0.65 * np.abs(normals @ light)
    dmin, dmax = pd.min(), pd.max()

    zbuf = np.full((H, W), -np.inf)
    shade = np.zeros((H, W))
    for i in range(len(tri)):
        (x0, x1, x2), (y0, y1, y2) = x[i], y[i]
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-12:
            continue  # edge-on triangle
        cx = np.arange(max(int(min(x[i])), 0), min(int(max(x[i])) + 2, W))
        cy = np.arange(max(int(min(y[i])), 0), min(int(max(y[i])) + 2, H))
        if not len(cx) or not len(cy):
            continue
        gx, gy = np.meshgrid(cx, cy)
        a = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
        b = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
        c = 1 - a - b
        inside = (a >= -1e-3) & (b >= -1e-3) & (c >= -1e-3)
        if not inside.any():
            continue
        depth = a * pd[i, 0] + b * pd[i, 1] + c * pd[i, 2]
        sub = zbuf[cy[0]:cy[-1] + 1, cx[0]:cx[-1] + 1]
        win = inside & (depth > sub)
        sub[win] = depth[win]
        shade[cy[0]:cy[-1] + 1, cx[0]:cx[-1] + 1][win] = lambert[i]

    hit = np.isfinite(zbuf)
    near = np.zeros_like(shade)
    near[hit] = (zbuf[hit] - dmin) / max(dmax - dmin, 1e-9)
    k = shade * (0.55 + 0.45 * near)  # depth cue: deeper floors read darker in orthographic views
    img = np.zeros((H, W, 4))
    img[..., 0], img[..., 1], img[..., 2] = 0.78 * k + 0.12, 0.84 * k + 0.12, 0.92 * k + 0.08
    img[..., 3] = hit.astype(float)
    img[..., :3] = np.clip(img[..., :3], 0, 1)
    return img, (umin, umin + (W - 1) / scale, vmin, vmin + (H - 1) / scale)


def _draw_view(ax, shape, view: View, rays: Rays, polylines, mesh, markers, size):
    u, v, w = view.basis()
    verts, tris = mesh
    if len(tris):
        img, extent = _raster(verts[tris], u, v, w)
        ax.imshow(img, extent=extent, origin="lower", interpolation="bilinear", zorder=1)

    eps = size * 1e-4
    visible, hidden = [], []
    for pl in polylines:
        for a, b in pairwise(pl):
            mid = (a + b) / 2
            blocked = rays.hits(mid + w * eps, w, 0.0, 1e9)
            (hidden if blocked else visible).append([(a @ u, a @ v), (b @ u, b @ v)])
    if hidden:
        ax.add_collection(LineCollection(hidden, colors="0.45", linewidths=0.6, linestyles=(0, (3, 2)), zorder=2))
    if visible:
        ax.add_collection(LineCollection(visible, colors="black", linewidths=0.9, zorder=3))

    for m in markers:
        p = np.asarray(m["point_mm"], float)
        ax.plot(p @ u, p @ v, marker="x", color="red", markersize=8, mew=2, zorder=5)
        ax.annotate(m["label"], (p @ u, p @ v), xytext=(4, 4), textcoords="offset points", fontsize=7,
                    color="red", zorder=6, bbox={"fc": "white", "ec": "none", "alpha": 0.7, "pad": 0.5})

    bb = shape.BoundingBox()
    corners = np.array([[x, y, z] for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)])
    pu, pv = corners @ u, corners @ v
    pad = 0.06 * max(np.ptp(pu), np.ptp(pv), 1.0)
    ax.set_xlim(pu.min() - pad, pu.max() + pad)
    ax.set_ylim(pv.min() - pad, pv.max() + pad)
    ax.set_aspect("equal")
    ax.set_title(view.name, fontsize=9)
    if view.axes:
        # Tick labels show world coordinates: u·p is the world coordinate of the labelled axis (negated for "-X").
        ax.set_xlabel(f"{view.axes[0]} (mm)", fontsize=8)
        ax.set_ylabel(f"{view.axes[1]} (mm)", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.grid(True, linewidth=0.3, alpha=0.5)
    else:
        ax.set_xticks([])
        ax.set_yticks([])


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def render_views(shape: cq.Shape, views=("top", "front", "right", "iso"), markers=(), title="") -> bytes:
    """Orthographic/pictorial views in one PNG. Visible edges solid, hidden edges dashed, faces shaded by angle.

    Axis tick values on orthographic views are world coordinates in mm along the labelled axis (for "-X" or "-Y",
    the negated coordinate). markers: [{"label", "point_mm"}] drawn as red crosses.
    """
    views = [VIEWS[v] for v in views]
    size = max(shape.BoundingBox().DiagonalLength, 1.0)
    rays, polylines, mesh = Rays(shape), _edge_polylines(shape), _tessellate(shape, size)
    cols = 1 if len(views) == 1 else 2
    rows = math.ceil(len(views) / cols)
    fig, axs = plt.subplots(rows, cols, figsize=(5.5 * cols, 5.0 * rows), squeeze=False)
    for ax, view in zip(axs.flat, views):
        _draw_view(ax, shape, view, rays, polylines, mesh, list(markers), size)
    for ax in list(axs.flat)[len(views):]:
        ax.axis("off")
    if title:
        fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    return _png(fig)


# --- sections ------------------------------------------------------------------------------------------------

_SECTION_AXES = {"x": ((1, 0, 0), (0, 1, 0), (0, 0, 1), ("Y", "Z")),
                 "y": ((0, 1, 0), (1, 0, 0), (0, 0, 1), ("X", "Z")),
                 "z": ((0, 0, 1), (1, 0, 0), (0, 1, 0), ("X", "Y"))}


def section(shape: cq.Shape, axis: str, offset: float):
    """Cut the part with the plane <axis> = offset. Returns (cq.Shape of section faces, area mm², regions)."""
    n, _, _, _ = _SECTION_AXES[axis]
    bb = shape.BoundingBox()
    size = 4 * max(bb.DiagonalLength, 1.0)
    c = np.array([(bb.xmin + bb.xmax) / 2, (bb.ymin + bb.ymax) / 2, (bb.zmin + bb.zmax) / 2])
    c[{"x": 0, "y": 1, "z": 2}[axis]] = offset
    plane = cq.Face.makePlane(size, size, cq.Vector(*c), cq.Vector(*n))
    cut = shape.intersect(plane)
    faces = cut.Faces()
    return cut, round(sum(f.Area() for f in faces), 3), len(faces)


def render_sections(shape: cq.Shape, axis: str, offsets, markers=()) -> tuple[bytes, list[dict]]:
    """One panel per offset: the cut face(s) filled, with the part's extent dashed for reference."""
    _, u, v, labels = _SECTION_AXES[axis]
    u, v = np.asarray(u, float), np.asarray(v, float)
    bb = shape.BoundingBox()
    corners = np.array([[x, y, z] for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)])
    pu, pv = corners @ u, corners @ v
    pad = 0.06 * max(np.ptp(pu), np.ptp(pv), 1.0)
    cols = 1 if len(offsets) == 1 else 2
    rows = math.ceil(len(offsets) / cols)
    fig, axs = plt.subplots(rows, cols, figsize=(5.5 * cols, 5.0 * rows), squeeze=False)
    info = []
    for ax, off in zip(axs.flat, offsets):
        cut, area, regions = section(shape, axis, float(off))
        info.append({"axis": axis, "offset_mm": float(off), "area_mm2": area, "regions": regions})
        for f in cut.Faces():
            fv, ft = f.tessellate(0.01, 0.2)
            fv = np.array([tuple(p) for p in fv])
            if len(ft):
                tri = fv[np.array(ft)]
                ax.add_collection(PolyCollection(np.stack([tri @ u, tri @ v], axis=-1), facecolors="#e8a87c",
                                                 edgecolors="#e8a87c", linewidths=0.4, antialiased=False,
                                                 zorder=1))
            segs = []
            for e in f.Edges():
                pts = np.array([tuple(p) for p in e.positions(np.linspace(0, 1, 6 if e.geomType() == "LINE" else 32))])
                segs += [[(a @ u, a @ v), (b @ u, b @ v)] for a, b in pairwise(pts)]
            ax.add_collection(LineCollection(segs, colors="black", linewidths=0.9, zorder=2))
        ax.add_patch(plt.Rectangle((pu.min(), pv.min()), np.ptp(pu), np.ptp(pv), fill=False, ls="--", lw=0.6,
                                   ec="0.5", zorder=0))
        for m in markers:
            p = np.asarray(m["point_mm"], float)
            ax.plot(p @ u, p @ v, marker="x", color="red", markersize=7, mew=2, zorder=5)
            ax.annotate(m["label"], (p @ u, p @ v), xytext=(4, 4), textcoords="offset points", fontsize=7,
                        color="red", zorder=6)
        ax.set_xlim(pu.min() - pad, pu.max() + pad)
        ax.set_ylim(pv.min() - pad, pv.max() + pad)
        ax.set_aspect("equal")
        ax.grid(True, linewidth=0.3, alpha=0.5)
        ax.tick_params(labelsize=7)
        ax.set_xlabel(f"{labels[0]} (mm)", fontsize=8)
        ax.set_ylabel(f"{labels[1]} (mm)", fontsize=8)
        ax.set_title(f"section {axis.upper()} = {off:g} mm  (area {area:g} mm², {regions} region(s))", fontsize=9)
    for ax in list(axs.flat)[len(offsets):]:
        ax.axis("off")
    fig.tight_layout()
    return _png(fig), info
