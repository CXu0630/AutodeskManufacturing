"""A part meant to pass: stock-size block, one pocket with corners at 1.3 x the 10 mm end mill's radius."""

import cadquery as cq


def build(corner_r=6.5, depth=8.0):
    plate = cq.Workplane("XY").box(100, 50, 25, centered=(True, True, False))
    pocket = (
        cq.Workplane("XY")
        .workplane(offset=25 - depth)
        .rect(60, 30)
        .extrude(depth)
        .edges("|Z")
        .fillet(corner_r)
    )
    return plate.cut(pocket)
