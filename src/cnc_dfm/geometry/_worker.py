"""Runs a user's CadQuery file in its own process and exports the result to BREP.

Usage: python -m cnc_dfm.geometry._worker MODEL ENTRYPOINT PARAMS_JSON OUT_BREP
The parent never imports the user's code; it only reads the BREP this writes.
"""

import json
import runpy
import sys


def main(model, entrypoint, params_json, out):
    import cadquery as cq

    params = json.loads(params_json)
    ns = runpy.run_path(model, run_name="__cnc_dfm_model__")
    if entrypoint not in ns:
        raise SystemExit(f"entrypoint {entrypoint!r} not found in {model}")
    obj = ns[entrypoint]
    if callable(obj) and not isinstance(obj, (cq.Workplane, cq.Shape)):
        obj = obj(**params)
    elif params:
        raise SystemExit(f"{entrypoint!r} is not callable, so model.parameters must be empty")
    notes = ns.get("MANUFACTURING_NOTES")
    if isinstance(obj, cq.Workplane):
        solids = [v for v in obj.vals() if isinstance(v, cq.Shape)]
        if not solids:
            raise SystemExit(f"{entrypoint!r} produced a Workplane with no shapes")
        shape = solids[0] if len(solids) == 1 else cq.Compound.makeCompound(solids)
    elif isinstance(obj, cq.Shape):
        shape = obj
    else:
        raise SystemExit(f"{entrypoint!r} returned {type(obj).__name__}, not a cq.Workplane or cq.Shape")
    if not shape.isValid():
        raise SystemExit("the model is not a valid solid")
    shape.exportBrep(out)
    if notes is not None:
        with open(out + ".notes.json", "w") as f:
            json.dump(notes, f, default=str)


if __name__ == "__main__":
    main(*sys.argv[1:5])
