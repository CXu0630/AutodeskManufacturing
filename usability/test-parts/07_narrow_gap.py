"""Defect: two free-standing fins 1.0 mm apart inside a pocket (pocket corners R4, so that is the only defect).
Expect: P-07.3 (gap between opposing walls >= 1.587 mm) fails."""
import cadquery as cq
pocket = cq.Workplane("XY").rect(50, 30).extrude(8).edges("|Z").fillet(4).translate((0, 0, 7.5 - 8))
fins = cq.Workplane("XY").pushPoints([(-2.5, 0), (2.5, 0)]).rect(4, 22).extrude(8).translate((0, 0, 7.5 - 8))
part = cq.Workplane("XY").box(60, 40, 15).cut(pocket).union(fins)
