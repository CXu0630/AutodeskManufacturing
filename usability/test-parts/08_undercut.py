"""Defect: closed T-slot: a 20 mm wide groove hidden under an 8 mm wide opening, closed at both ends,
so it can't be reached from any single straight approach.
Expect: U-01 (undercut) finding; cost model can't see the hidden part either."""
import cadquery as cq
block = cq.Workplane("XY").box(80, 50, 30)
neck = cq.Workplane("XY").rect(60, 8).extrude(10).edges("|Z").fillet(3.9).translate((0, 0, 15 - 10))
under = cq.Workplane("XY").rect(60, 20).extrude(6).edges("|Z").fillet(5).translate((0, 0, 15 - 16))
part = block.cut(neck).cut(under)
