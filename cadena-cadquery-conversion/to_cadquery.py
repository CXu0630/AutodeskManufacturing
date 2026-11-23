"""CADENA DSL -> plain CadQuery, in millimetres.

CADENA programs call `cadgen` ops (extrude, hole, orto_cut, revolve, shell, ...)
whose behaviour depends on values resolved at runtime from the evolving solid:
the workplane offset snaps to the nearest surface, hole cutters pick a face by
the surface normal and are extended along it, and new bodies are nudged inward.
Text rewriting can't recover those, so this module replays the program: for each
step it resolves the runtime values on the current solid, emits an equivalent
plain-CadQuery line with literals, then runs the original op to advance.

Programs live in CADENA's normalized frame (mesh bbox centred at the origin,
largest extent scaled to 200). Every length is multiplied by `scale` while
emitting, and the finished solid is translated back by `center`, so the output
is in the part's original millimetres.

Runs only inside the Modal image: it imports `cadgen`, and every op `eval`s a
model-generated sketch string.
"""

import ast
import json
from pathlib import Path

NORMALIZED_EXTENT = 200.0
OFFSET_INDEX = {"XY": 2, "YZ": 0, "ZX": 1}
NORMAL_AXIS = {"XY": "Z", "YZ": "X", "ZX": "Y"}
SUPPORTED = {"extrude", "hole", "orto_cut", "revolve", "shell"}

# Positional args of Sketch methods that are not lengths (angles, counts).
NON_LENGTH_POS = {
    "rect": {2},
    "ellipse": {2},
    "slot": {2},
    "regularPolygon": {1, 2},
    "trapezoid": {2, 3, 4},
    "rarray": {2, 3},
    "parray": {1, 2, 3},
}
NON_LENGTH_KW = {"angle", "a1", "a2", "nx", "ny", "n", "mode", "tag", "forConstruction"}
KNOWN_SKETCH_METHODS = {
    "sketch", "push", "rect", "circle", "segment", "arc", "close", "assemble",
    "finalize", "polygon", "ellipse", "slot", "regularPolygon", "trapezoid",
    "rarray", "parray", "reset", "clean", "hull", "vertices", "edges", "faces",
    "fillet", "chamfer",
}


def normalization(mesh_path: str) -> tuple[float, tuple[float, float, float]]:
    """Scale (mm per normalized unit) and centre, matching CADENA's utils/pipeline.py."""
    import trimesh

    mesh = trimesh.load(mesh_path)
    center = (mesh.bounds[0] + mesh.bounds[1]) / 2.0
    extent = float(max(mesh.extents))
    return extent / NORMALIZED_EXTENT, tuple(float(c) for c in center)


def fmt(x: float) -> str:
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _scale_node(node: ast.AST, k: float) -> ast.AST:
    """Multiply every numeric literal under `node` by k."""

    class Scaler(ast.NodeTransformer):
        def visit_UnaryOp(self, n):
            if isinstance(n.op, ast.USub) and isinstance(n.operand, ast.Constant) and isinstance(n.operand.value, (int, float)):
                return ast.Constant(-n.operand.value * k)
            return self.generic_visit(n)

        def visit_Constant(self, n):
            if isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
                return ast.Constant(n.value * k)
            return n

    return Scaler().visit(node)


def scale_sketch(sketch: str, k: float, warnings: list) -> str:
    """Scale the length arguments of a Sketch method chain, leaving angles and counts."""
    tree = ast.parse(sketch.strip().lstrip("."), mode="eval")

    class Calls(ast.NodeTransformer):
        def visit_Call(self, call):
            self.generic_visit(call)  # inner calls of the chain first
            name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
            if name not in KNOWN_SKETCH_METHODS:
                warnings.append(f"unknown sketch method {name!r}: all numeric args scaled")
            skip = set(NON_LENGTH_POS.get(name, ()))
            # arc(center, r, start_angle, sweep_angle) form
            if name == "arc" and len(call.args) == 4 and isinstance(call.args[1], (ast.Constant, ast.UnaryOp)):
                skip = {2, 3}
            call.args = [a if i in skip else _scale_node(a, k) for i, a in enumerate(call.args)]
            for kw in call.keywords:
                if kw.arg not in NON_LENGTH_KW:
                    kw.value = _scale_node(kw.value, k)
            return call

    out = ast.unparse(Calls().visit(tree))
    # tidy float noise from scaling, e.g. 12.000000000000002
    return _round_literals(out)


def _round_literals(src: str) -> str:
    tree = ast.parse(src, mode="eval")

    class R(ast.NodeTransformer):
        def visit_Constant(self, n):
            if isinstance(n.value, float):
                return ast.Constant(round(n.value, 4))
            return n

    return ast.unparse(R().visit(tree))


def parse_step(step: str) -> tuple[str, list, dict]:
    """'r=extrude(r,(0,0,7.5),"XY","sketch()...",-15)' -> ('extrude', [ (0,0,7.5), 'XY', ...])."""
    node = ast.parse(step.strip(), mode="exec").body[0]
    if not (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)):
        raise ValueError(f"not an op call: {step[:80]}")
    call = node.value
    op = call.func.id
    args = [ast.literal_eval(a) for a in call.args[1:]]  # drop the leading `r`
    kwargs = {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords}
    return op, args, kwargs


def convert(steps: list[str], scale: float, center: tuple[float, float, float]) -> dict:
    """Replay CADENA steps; return plain CadQuery source in mm plus the replayed DSL solid."""
    import cadgen  # noqa: F401  (CADENA runtime, on PYTHONPATH in the Modal image)
    from cadgen.extrude import _surface_translation
    from cadgen.hole import _dominant_axis_selector
    from cadgen.surface_sampling import (
        closest_surface_point_from_compound,
        precompute_surface_compound,
        shape_from_cad_object,
    )
    from cadgen import extrude as m_extrude, hole as m_hole, orto_cut as m_orto, revolve as m_revolve, shell as m_shell

    ops = {
        "extrude": m_extrude.extrude,
        "hole": m_hole.hole,
        "orto_cut": m_orto.orto_cut,
        "revolve": m_revolve.revolve,
        "shell": m_shell.shell,
    }
    k = scale
    lines = [
        "import cadquery as cq",
        "",
        f"# Converted from a CADENA-RL program. Units: mm (normalized frame x {fmt(k)}, then moved to the original position).",
        "r = None",
    ]
    warnings: list[str] = []
    r = None

    def snapped(point):
        shape = shape_from_cad_object(r)
        sp = closest_surface_point_from_compound(precompute_surface_compound(shape), tuple(float(v) for v in point))
        return shape, sp

    def add_body(var: str):
        lines.append(f"r = {var} if r is None else r.union({var})")

    for i, step in enumerate(steps):
        op, args, kwargs = parse_step(step)
        if op not in SUPPORTED:
            raise NotImplementedError(f"step {i}: op {op!r} not supported yet")
        lines.append(f"\n# step {i + 1}: {op}")

        if op in ("extrude", "shell"):
            point, wp, sketch, height = args[0], args[1], args[2], float(args[3])
            on_surface = op == "shell" or bool(kwargs.get("point_on_surface", args[4] if len(args) > 4 else True))
            if r is None or not on_surface:
                offset, nudge = float(point[OFFSET_INDEX[wp]]), None
            else:
                shape, sp = snapped(point)
                offset = sp.toTuple()[OFFSET_INDEX[wp]]
                nudge = _surface_translation(shape, sp, NORMALIZED_EXTENT)
            sk = scale_sketch(sketch, k, warnings)
            prof = f"cq.Workplane('{wp}').workplane(offset={fmt(offset * k)}).{sk}"
            if op == "extrude":
                lines.append(f"b = {prof}.extrude({fmt(height * k)})")
            else:
                wall, bottom = float(args[4]), max(0.0, float(args[5]))
                ax = NORMAL_AXIS[wp]
                lines.append(f"p = {prof}")
                lines.append(f"b = p.extrude({fmt(height * k)}).faces('>{ax} or <{ax}').shell({fmt(-wall * k)}, kind='intersection')")
                if bottom > 1e-6:
                    lines.append(f"b = b.union(p.extrude({fmt((bottom if height >= 0 else -bottom) * k)}))")
            if nudge is not None:
                lines.append(f"b = b.translate(({', '.join(fmt(v * k) for v in nudge)}))  # inward nudge, avoids coplanar booleans")
            add_body("b")

        elif op in ("hole", "orto_cut"):
            point, wp, sketch, height = args[0], args[1], args[2], float(args[3])
            shape, sp = snapped(point)
            offset = sp.toTuple()[OFFSET_INDEX[wp]]
            sign, axis = _dominant_axis_selector(shape, sp)
            direction = [0, 0, 0]
            direction["XYZ".index(axis)] = (1 if sign == ">" else -1) * 10 * k
            sk = scale_sketch(sketch, k, warnings)
            lines.append(f"c = cq.Workplane('{wp}').workplane(offset={fmt(offset * k)}).{sk}.extrude({fmt(height * k)})")
            lines.append(
                f"c = c.union(cq.Solid.extrudeLinear(c.faces('{sign}{axis}').val().outerWire(), [], "
                f"cq.Vector({', '.join(fmt(v) for v in direction)})))  # extend cutter past the surface"
            )
            lines.append("r = r.cut(c)")

        elif op == "revolve":
            point, wp, sketch, angle, rev_axis = args[0], args[1], args[2], float(args[3]), args[4]
            from cadgen.revolve import _revolve_axis_points

            if r is None:
                axis_point = tuple(float(v) for v in point)
            else:
                _, sp = snapped(point)
                axis_point = sp.toTuple()
            offset = axis_point[OFFSET_INDEX[wp]]
            p0, p1 = _revolve_axis_points(axis_point, wp, rev_axis)
            p0s = f"({fmt(p0[0] * k)}, {fmt(p0[1] * k)})"
            p1s = f"({fmt(p0[0] * k + (p1[0] - p0[0]))}, {fmt(p0[1] * k + (p1[1] - p0[1]))})"  # axis direction, unit length
            sk = scale_sketch(sketch, k, warnings)
            lines.append(f"b = cq.Workplane('{wp}').workplane(offset={fmt(offset * k)}).{sk}.revolve({fmt(angle)}, {p0s}, {p1s})")
            add_body("b")

        r = ops[op](r, *args, **kwargs)

    lines.append(f"\nresult = r.translate(({', '.join(fmt(c) for c in center)}))")
    return {"source": "\n".join(lines) + "\n", "dsl_solid": r, "warnings": warnings}


def check(source: str, dsl_solid, scale: float, center, original_mesh: str) -> dict:
    """Build the emitted program and compare it with the replayed DSL and the original part."""
    import cadquery as cq
    import numpy as np
    import trimesh

    ns: dict = {}
    exec(source, ns)
    emitted = ns["result"].val()
    reference = dsl_solid.val().scale(scale).translate(cq.Vector(*center))

    sym = emitted.cut(reference).Volume() + reference.cut(emitted).Volume()
    rel_mismatch = sym / max(reference.Volume(), 1e-9)

    def to_trimesh(shape):
        verts, tris = shape.tessellate(0.01, 0.2)
        return trimesh.Trimesh([v.toTuple() for v in verts], tris)

    pred = to_trimesh(emitted)
    gt = trimesh.load(original_mesh)
    # point-to-surface distances both ways (point-to-point sampling adds a ~1 mm floor)
    a = pred.sample(5000)
    b = gt.sample(5000)
    import point_cloud_utils as pcu

    def to_surface(points, mesh):
        return pcu.closest_points_on_mesh(
            np.ascontiguousarray(points, dtype=np.float64),
            np.ascontiguousarray(mesh.vertices, dtype=np.float64),
            np.ascontiguousarray(mesh.faces, dtype=np.int32),
        )[0]

    d_ab = np.abs(to_surface(a, gt))
    d_ba = np.abs(to_surface(b, pred))
    bb = emitted.BoundingBox()
    return {
        "emitted_vs_dsl_rel_mismatch": round(rel_mismatch, 6),
        "volume_mm3": round(emitted.Volume(), 2),
        "original_volume_mm3": round(abs(gt.volume), 2),
        "bbox_mm": [round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2)],
        "hausdorff_mm": round(float(max(d_ab.max(), d_ba.max())), 3),
        "mean_deviation_mm": round(float((d_ab.mean() + d_ba.mean()) / 2), 3),
    }


def convert_part(greedy_json: str, mesh_path: str, out_dir: str) -> dict:
    data = json.loads(Path(greedy_json).read_text())
    scale, center = normalization(mesh_path)
    # replay the best prefix: `steps` can also hold a final attempt that failed and was dropped
    best = data["prefixes"][-1]
    steps = [ln for ln in best.splitlines() if ln.startswith("r=") or ln.startswith("r =")][1:]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "cadena_program.py").write_text(best + "\n")

    # One mesh in, one CadQuery out: if the full program fails to replay or check,
    # drop trailing steps until a prefix converts, and record what was dropped.
    errors = []
    for n in range(len(steps), 0, -1):
        try:
            result = convert(steps[:n], scale, center)
            metrics = check(result["source"], result["dsl_solid"], scale, center, mesh_path)
        except Exception as e:
            errors.append({"step": n, "op": parse_step(steps[n - 1])[0] if steps else None,
                           "error": f"{type(e).__name__}: {e}"[:500]})
            continue
        warnings = list(result["warnings"])
        if n < len(steps):
            warnings.append(f"dropped the last {len(steps) - n} of {len(steps)} steps: they failed to replay")
        (out / "cadquery_mm.py").write_text(result["source"])
        report = {"scale_mm_per_unit": scale, "center_mm": center, "steps_total": len(steps),
                  "steps_converted": n, "dropped_step_errors": errors, "warnings": warnings}
        report.update(metrics)
        (out / "report.json").write_text(json.dumps(report, indent=2))
        return report
    raise RuntimeError(f"no prefix of the {len(steps)}-step program converts: {errors}")
