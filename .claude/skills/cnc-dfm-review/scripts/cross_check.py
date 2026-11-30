"""Independent cross-checks for the review step: each re-measures one quantity by a different method than the
recognizers, and prints a `cross_checks[]` entry for review.json (schemas/review.schema.json).

  python scripts/cross_check.py bbox --request R
  python scripts/cross_check.py thickness --request R --feature FEATURE_ID [--quantity wall_thickness]
  python scripts/cross_check.py depth --request R --feature FEATURE_ID [--quantity hole_depth]
  python scripts/cross_check.py params --request R

Methods:
  bbox       optimal B-rep bounding box (BRepBndLib.AddOptimal), not CadQuery's BoundingBox
  thickness  ray casts both ways along the feature axis from its point; sum of the first hits
  depth      one ray from the feature's entry point into the part along -axis; first hit
  params     reads the model's parameter defaults and literal assignments from its source, without running it
"""

import argparse
import ast
import json
import sys
from pathlib import Path

from cnc_dfm import contracts, request


class CrossCheckError(ValueError):
    """The check cannot be made (e.g. a ray left the part); use another method."""


def _features(req):
    path = Path("runs") / req["request_id"] / f"iter-{req['iteration']}" / "features.json"
    return contracts.load_validated(path, "feature_inventory")


def _shape(req, ctx):
    from cnc_dfm.geometry import loader

    shape = loader.load(req["model"], ctx.options["timeout_s"])[0]
    solids = shape.Solids()
    return solids[0] if len(solids) == 1 else shape


def _record(quantity, feature_id, script, independent, tol, method, detail):
    if isinstance(script, list):
        agree = all(abs(a - b) <= tol for a, b in zip(sorted(script), sorted(independent)))
        script, independent = max(script), max(independent)
    else:
        agree = abs(script - independent) <= tol
    return {
        "quantity": quantity,
        "feature_id": feature_id,
        "script_value": round(script, 4),
        "independent_value": round(independent, 4),
        "tolerance": tol,
        "method": method,
        "method_detail": detail,
        "agree": agree,
    }


def _hits(shape, point, direction):
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector

    ix = IntCurvesFace_ShapeIntersector()
    ix.Load(shape.wrapped, 1e-7)
    ix.Perform(gp_Lin(gp_Pnt(*point), gp_Dir(*direction)), 1e-7, 1e9)
    return sorted(ix.WParameter(i) for i in range(1, ix.NbPnt() + 1))


def bbox(req, ctx, inv):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib

    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(_shape(req, ctx).wrapped, box, False, False)
    x0, y0, z0, x1, y1, z1 = box.Get()
    script = inv["part"]["bbox_mm"]["size"]
    return _record(
        "bounding_box",
        None,
        script,
        [x1 - x0, y1 - y0, z1 - z0],
        0.01,
        "bounding_box",
        "BRepBndLib.AddOptimal on the exact B-rep",
    )


def _feature(inv, fid):
    for f in inv["features"]:
        if f["feature_id"] == fid:
            return f
    raise CrossCheckError(f"feature {fid} not in features.json")


def thickness(req, ctx, inv, feature, quantity=None):
    f = _feature(inv, feature)
    q = quantity or "wall_thickness"
    p, a = f["location"]["point_mm"], f["location"]["axis"]
    shape = _shape(req, ctx)
    up, down = _hits(shape, p, a), _hits(shape, p, [-x for x in a])
    if not up or not down:
        raise CrossCheckError("ray left the part without a hit; the feature point is not inside material")
    return _record(
        q,
        f["feature_id"],
        f["parameters"][q],
        up[0] + down[0],
        0.01,
        "ocp_distance",
        f"ray casts both ways along {a} from {p}",
    )


def depth(req, ctx, inv, feature, quantity=None):
    f = _feature(inv, feature)
    q = quantity or "hole_depth"
    p, a = f["location"]["point_mm"], f["location"]["axis"]
    start = [x + 1e-3 * y for x, y in zip(p, [-v for v in a])]
    hits = _hits(_shape(req, ctx), start, [-x for x in a])
    if not hits:
        raise CrossCheckError("ray went through the part: the hole is through; compare with the part thickness instead")
    return _record(
        q,
        f["feature_id"],
        f["parameters"][q],
        hits[0],
        0.05,
        "ocp_distance",
        f"ray from the entry {p} along {[-x for x in a]}; a drill point adds its cone height",
    )


def params(req):
    tree = ast.parse(Path(req["model"]["path"]).read_text(encoding="utf-8"))
    values = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == req["model"].get("entrypoint"):
            names = [a.arg for a in node.args.args][-len(node.args.defaults) :] if node.args.defaults else []
            for name, default in zip(names, node.args.defaults):
                try:
                    values[name] = ast.literal_eval(default)
                except ValueError:
                    pass
        elif (
            isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
        ):
            try:
                values[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    values.update(req["model"].get("parameters") or {})
    return {
        "model_parameters": values,
        "note": "defaults from the source, overridden by request parameters; "
        "compare by hand and record a cross_check with method model_parameters",
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("method", choices=["bbox", "thickness", "depth", "params"])
    p.add_argument("--request", required=True)
    p.add_argument("--feature")
    p.add_argument("--quantity")
    args = p.parse_args(argv)
    req, ctx = request.load(args.request)
    try:
        if args.method == "params":
            out = params(req)
        elif args.method == "bbox":
            out = bbox(req, ctx, _features(req))
        else:
            fn = thickness if args.method == "thickness" else depth
            out = fn(req, ctx, _features(req), args.feature, args.quantity)
    except CrossCheckError as err:
        sys.exit(str(err))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
