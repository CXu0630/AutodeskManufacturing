"""Defect: 8 mm hole with 0.4 mm material to the side wall; a second hole broken by the edge (about 40 % open).
Expect: H-06.1 (material to wall >= 0.762 mm) fails; H-05.2 (>= 75 % of the hole inside) fails."""
import cadquery as cq
part = (cq.Workplane("XY").box(60, 40, 12)
        .faces(">Z").workplane().pushPoints([(-30 + 4 + 0.4, 0)]).hole(8)
        .faces(">Z").workplane().pushPoints([(30 - 2.4, 10)]).hole(8))
