"""Defect: pocket with sharp (R0) inside vertical corners, slot with R0.3 corners.
Expect: F-01 (radius > 0) and F-02.1 (>= 0.381 mm) fail; F-03/F-04 advisories."""
import cadquery as cq
part = (cq.Workplane("XY").box(80, 60, 15)
        .faces(">Z").workplane().center(-12, 0).rect(30, 30).cutBlind(-6))
slot = (cq.Workplane("XY").rect(6, 30).extrude(6).edges("|Z").fillet(0.3).translate((22, 0, 7.5 - 6)))
part = part.cut(slot)
