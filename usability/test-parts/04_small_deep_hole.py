"""Defect: 2 mm blind hole 30 mm deep (15 x D), and a 1 mm through hole.
Expect: H-04 (diameter >= 3 mm) and H-03.1 (depth <= 10 x D) fail; H-03.2 advisory."""
import cadquery as cq
part = (cq.Workplane("XY").box(50, 30, 40)
        .faces(">Z").workplane().center(-10, 0).hole(2, 30)
        .faces(">Z").workplane().center(20, 0).hole(1))
