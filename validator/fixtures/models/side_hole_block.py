"""A block with a hole drilled from the side: reachable on a 5-axis machine, not from the top or bottom."""

import cadquery as cq


def build(hole_d=6.0):
    block = cq.Workplane("XY").box(60, 40, 30, centered=(True, True, False))
    return block.faces(">X").workplane(centerOption="CenterOfBoundBox").hole(hole_d)
