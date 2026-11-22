"""Sensor plate used by fixtures/examples: a pocket with near-sharp corners, a deep dowel hole and an M4 tap hole.

Defects by design: 0.3 mm pocket corners (F-02.1), dowel depth/diameter 10.7 (H-03.1, locked → conflict),
0.74 mm walls between the pocket and the ±Y faces (W-01.1 fail, 0.022 mm under the 0.762 mm minimum).
"""

import cadquery as cq


def build(corner_r=0.3, pocket_w=48.52, dowel_d=3.0, dowel_depth=32.0, tap_depth=12.0, tap_x=-30.0):
    plate = cq.Workplane("XY").box(80, 50, 40, centered=(True, True, False))
    pocket = (
        cq.Workplane("XY").workplane(offset=30).rect(40, pocket_w).extrude(10)
        .edges("|Z").fillet(corner_r)
    )  # fmt: skip
    plate = plate.cut(pocket)
    plate = plate.faces(">Z").workplane(origin=(0, 0, 40)).pushPoints([(30, 15)]).hole(dowel_d, dowel_depth)
    return plate.faces(">Z").workplane(origin=(0, 0, 40)).pushPoints([(tap_x, 15)]).hole(3.3, tap_depth)
