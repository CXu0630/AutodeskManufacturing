"""Synthetic test parts for the conversion service.

Twenty machined-style metal parts built in CadQuery, so each one has a known
source program to compare CADENA's reconstruction against. A few carry
deliberate DFM defects (labelled in `defects`) for later use by the DFM agent.
Even-numbered parts are exported as STEP, odd as STL, to exercise both paths.

Runs locally with the project venv:
    .venv/bin/python cadena-cadquery-conversion/test_parts.py OUT_DIR
"""

import json
from pathlib import Path


def _parts(cq):
    W = cq.Workplane

    def plate_4_holes():
        return W("XY").box(80, 50, 6).faces(">Z").workplane().rect(64, 34, forConstruction=True).vertices().hole(6)

    def l_bracket():
        b = W("XY").box(60, 40, 5).union(W("XY").box(60, 5, 40).translate((0, -17.5, 22.5)))
        return b.faces("<Z").workplane().pushPoints([(-18, 5), (18, 5)]).hole(6)

    def rounded_pocket_plate():
        return W("XY").box(90, 60, 15).faces(">Z").workplane().rect(60, 30).cutBlind(-8).edges("|Z and (not >X) and (not <X) and (not >Y) and (not <Y)").fillet(5)

    def sharp_pocket_plate():  # defect: sharp internal pocket corners
        return W("XY").box(90, 60, 15).faces(">Z").workplane().rect(60, 30).cutBlind(-8)

    def flange():
        f = W("XY").circle(50).extrude(8).faces(">Z").workplane().circle(22).extrude(22)
        f = f.faces(">Z").workplane().hole(20)
        return f.faces("<Z").workplane().polarArray(38, 0, 360, 6).hole(7)

    def stepped_shaft():
        return W("XZ").polyline([(0, 0), (10, 0), (10, 40), (15, 40), (15, 90), (8, 90), (8, 120), (0, 120)]).close().revolve(360, (0, 0, 0), (0, 1, 0))

    def bushing():
        return W("XY").circle(20).circle(12).extrude(30).faces(">Z").chamfer(1)

    def counterbored_block():
        return W("XY").box(70, 40, 20).faces(">Z").workplane().pushPoints([(-20, 0), (20, 0)]).cboreHole(8, 14, 6)

    def u_channel():
        return W("XZ").polyline([(-30, 0), (30, 0), (30, 40), (24, 40), (24, 6), (-24, 6), (-24, 40), (-30, 40)]).close().extrude(100)

    def thin_shell_box():  # defect: 0.8 mm walls
        return W("XY").box(60, 40, 30).faces(">Z").shell(-0.8)

    def boss_plate():
        return W("XY").box(80, 80, 8).faces(">Z").workplane().circle(15).extrude(20).faces(">Z").workplane().hole(10)

    def deep_narrow_hole():  # defect: 3 mm hole, 60 mm deep (20xD)
        return W("XY").box(30, 30, 70).faces(">Z").workplane().hole(3, 60)

    def chamfered_block():
        return W("XY").box(50, 40, 30).edges("|Z").chamfer(4).faces(">Z").workplane().hole(12)

    def filleted_bracket():
        return W("XY").box(70, 30, 8).union(W("XY").box(8, 30, 50).translate((-31, 0, 29))).edges("|Y").fillet(2)

    def slotted_plate():
        return W("XY").box(100, 40, 6).faces(">Z").workplane().pushPoints([(-25, 0), (25, 0)]).slot2D(30, 8).cutThruAll()

    def t_slot_block():
        b = W("XY").box(80, 50, 30)
        slot = W("XZ").polyline([(-5, 30), (5, 30), (5, 22), (10, 22), (10, 14), (-10, 14), (-10, 22), (-5, 22)]).close().extrude(-25, both=True)
        return b.translate((0, 0, 15)).cut(slot)

    def hex_standoff():
        return W("XY").polygon(6, 12).extrude(25).faces(">Z").workplane().hole(4)

    def cross_hole_pin():
        p = W("XY").circle(8).extrude(50)
        return p.cut(W("YZ").workplane(offset=-10).center(0, 35).circle(2.5).extrude(20))

    def ribbed_plate():  # defect: 1 mm ribs, 15 mm tall
        p = W("XY").box(100, 60, 4)
        for x in (-30, 0, 30):
            p = p.union(W("XY").box(1, 60, 15).translate((x, 0, 9.5)))
        return p

    def motor_mount():
        p = W("XY").box(70, 70, 8).faces(">Z").workplane().hole(22)
        p = p.faces(">Z").workplane().rect(47, 47, forConstruction=True).vertices().hole(3.4)
        return p.faces("<Z").workplane().rect(60, 60).rect(30, 30).cutBlind(-3)

    return [
        ("plate_4_holes", plate_4_holes, []),
        ("l_bracket", l_bracket, []),
        ("rounded_pocket_plate", rounded_pocket_plate, []),
        ("sharp_pocket_plate", sharp_pocket_plate, ["sharp_internal_corner"]),
        ("flange", flange, []),
        ("stepped_shaft", stepped_shaft, []),
        ("bushing", bushing, []),
        ("counterbored_block", counterbored_block, []),
        ("u_channel", u_channel, []),
        ("thin_shell_box", thin_shell_box, ["thin_wall"]),
        ("boss_plate", boss_plate, []),
        ("deep_narrow_hole", deep_narrow_hole, ["deep_hole"]),
        ("chamfered_block", chamfered_block, []),
        ("filleted_bracket", filleted_bracket, []),
        ("slotted_plate", slotted_plate, []),
        ("t_slot_block", t_slot_block, []),
        ("hex_standoff", hex_standoff, []),
        ("cross_hole_pin", cross_hole_pin, []),
        ("ribbed_plate", ribbed_plate, ["thin_wall"]),
        ("motor_mount", motor_mount, []),
    ]


def generate(out_dir: str) -> list[dict]:
    import inspect

    import cadquery as cq

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for i, (name, build, defects) in enumerate(_parts(cq)):
        entry = {"id": f"{i:02d}_{name}", "defects": defects, "source": inspect.getsource(build)}
        try:
            shape = build().val()
            if not shape.isValid():
                raise ValueError("invalid solid")
            ext = "step" if i % 2 == 0 else "stl"
            path = out / f"{entry['id']}.{ext}"
            cq.exporters.export(shape, str(path))
            bb = shape.BoundingBox()
            entry.update(file=path.name, volume=round(shape.Volume(), 2), bbox=[round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2)])
        except Exception as e:  # keep going; report failures in the manifest
            entry["error"] = f"{type(e).__name__}: {e}"
        manifest.append(entry)
        print(entry["id"], entry.get("file") or entry["error"])
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        sys.exit("usage: test_parts.py OUT_DIR")
    generate(sys.argv[1])
