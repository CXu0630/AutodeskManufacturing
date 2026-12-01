"""Geometry layer: run CadQuery code safely, read faces, export a colored GLB.

The CadQuery script runs in a separate Python process with a timeout, because
user code is arbitrary Python. The child process writes a BREP file; the
parent loads it and does the face work.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import cadquery as cq
import numpy as np
import trimesh
from OCP.BRepAdaptor import BRepAdaptor_Surface

CACHE_DIR = os.path.join(tempfile.gettempdir(), "manusense_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

RUNNER = r'''
import sys, cadquery as cq
code = sys.stdin.read()
ns = {}
exec(compile(code, "<part>", "exec"), ns)
obj = ns.get("part") or ns.get("result")
if obj is None:
    raise SystemExit("The script must assign the final shape to a variable named `part`.")
shape = obj.val() if isinstance(obj, cq.Workplane) else obj
shape.exportBrep(sys.argv[1])
'''

# Colors (RGBA 0-255). Kept in one place so the UI legend can match.
BASE = (166, 176, 168, 255)   # warm grey: reads neutral under the viewer's cool light
HIGH = (217, 72, 15, 255)
MEDIUM = (232, 163, 23, 255)
RESOLVED = (47, 125, 87, 255)
SELECTED = (23, 24, 26, 255)


@dataclass
class FaceInfo:
    index: int
    kind: str                     # PLANE, CYLINDER, ...
    center: tuple
    normal: tuple | None = None   # planes
    radius: float | None = None   # cylinders
    axis: tuple | None = None     # cylinders
    area: float = 0.0


@dataclass
class Part:
    status: str
    part_id: str = ""
    shape: object | None = None
    faces: list = field(default_factory=list)
    bbox: tuple = (0, 0, 0)
    message: str = ""


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def _build(code: str, timeout: int = 30) -> tuple[str, str, str | None]:
    """Run the script in a subprocess unless its BREP is cached. Returns (part id, brep path, error)."""
    pid = _hash(code)
    brep = os.path.join(CACHE_DIR, f"{pid}.brep")
    if not os.path.exists(brep):
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", RUNNER, brep],
                input=code, capture_output=True, text=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return pid, brep, f"The script took longer than {timeout} s and was stopped."
        if proc.returncode != 0 or not os.path.exists(brep):
            out = (proc.stderr or proc.stdout).strip()
            err = out.splitlines()
            # The user's line, from the last traceback frame in their script (usability U12: no line number).
            lines = re.findall(r'File "<part>", line (\d+)', out)
            return pid, brep, (err[-1] if err else "The script failed.") + (f" (line {lines[-1]})" if lines else "")
    return pid, brep, None


def prebuild(codes: list[str]) -> None:
    """Build several scripts in parallel subprocesses to fill the BREP cache (no OCC work in threads)."""
    todo = list(dict.fromkeys(codes))
    if len(todo) > 1:
        with ThreadPoolExecutor(max_workers=min(4, len(todo))) as ex:
            list(ex.map(_build, todo))


def run_cadquery(code: str, timeout: int = 30) -> Part:
    """Execute a CadQuery script in a subprocess and load the result."""
    pid, brep, err = _build(code, timeout)
    if err:
        return Part("error", pid, message=err)
    shape = cq.Shape.importBrep(brep)
    bb = shape.BoundingBox()
    return Part("ok", pid, shape, describe_faces(shape), (round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2)))


def describe_faces(shape) -> list[FaceInfo]:
    out = []
    for i, f in enumerate(shape.Faces()):
        kind = f.geomType()
        c = f.Center()
        info = FaceInfo(i, kind, (c.x, c.y, c.z), area=f.Area())
        if kind == "PLANE":
            n = f.normalAt()
            info.normal = (round(n.x, 4), round(n.y, 4), round(n.z, 4))
        elif kind == "CYLINDER":
            cyl = BRepAdaptor_Surface(f.wrapped).Cylinder()
            d = cyl.Axis().Direction()
            info.radius = round(cyl.Radius(), 4)
            info.axis = (round(abs(d.X()), 4), round(abs(d.Y()), 4), round(abs(d.Z()), 4))
        out.append(info)
    return out


def export_glb(part: Part, face_colors: dict[int, tuple], tag: str = "") -> str:
    """Tessellate each face, color it, and write a GLB the viewer can show."""
    key = _hash(part.part_id + repr(sorted(face_colors.items())) + repr(BASE) + tag)
    path = os.path.join(CACHE_DIR, f"{key}.glb")
    if os.path.exists(path):
        return path
    # Group faces by color: one mesh + one matte material per color.
    groups: dict[tuple, list] = {}
    for i, f in enumerate(part.shape.Faces()):
        verts, tris = f.tessellate(0.05, 0.2)
        if not tris:
            continue
        v = np.array([(p.x, p.y, p.z) for p in verts], dtype=float)
        groups.setdefault(face_colors.get(i, BASE), []).append(trimesh.Trimesh(v, np.array(tris, dtype=np.int64), process=False))
    rot = trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0])   # CAD Z-up -> glTF Y-up
    scene = trimesh.Scene()
    for color, parts in groups.items():
        m = trimesh.util.concatenate(parts)
        m.merge_vertices(merge_tex=True, merge_norm=True)
        m.apply_transform(rot)
        mat = trimesh.visual.material.PBRMaterial(
            baseColorFactor=[_lin(c) for c in color[:3]] + [1.0], metallicFactor=0.0, roughnessFactor=0.75)
        m.visual = trimesh.visual.TextureVisuals(material=mat)
        scene.add_geometry(m)
    scene.export(path)
    return path


def _lin(c8: int) -> float:
    """sRGB 0-255 to linear 0-1 (glTF color factors are linear)."""
    c = c8 / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def camera_for(part: Part, alpha: float = 35, beta: float = 62) -> tuple:
    x, y, z = part.bbox if part.status == "ok" else (80, 50, 20)
    return (alpha, beta, round(1.3 * (x * x + y * y + z * z) ** 0.5, 1))
