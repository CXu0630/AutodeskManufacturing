"""Defect: 8 mm wide slot pocket 45 mm deep (about 11 x the largest tool that fits).
Expect: P-01.1 (cavity depth <= 6 x tool) and P-01.2 fail; F-07 (depth vs corner radius) advisory."""
import cadquery as cq
slot = cq.Workplane("XY").rect(8, 40).extrude(45).edges("|Z").fillet(2).translate((0, 0, 25 - 45))
part = cq.Workplane("XY").box(40, 60, 50).cut(slot)
