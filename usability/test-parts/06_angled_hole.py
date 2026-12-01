"""Defect: 6 mm hole drilled at 30 degrees to the top face's normal.
Expect: H-07.1 (entry face normal to the hole axis) advisory fails; extra approach direction (cost: extra clamp)."""
import cadquery as cq
block = cq.Workplane("XY").box(60, 40, 20)
drill = cq.Workplane("XY").circle(3).extrude(60).translate((0, 0, -30)).rotate((0, 0, 0), (0, 1, 0), 30)
part = block.cut(drill)
