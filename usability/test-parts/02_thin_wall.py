"""Defect: deep pocket leaves a 0.5 mm side wall, 25 mm tall.
Expect: W-01.1 (metal wall >= 0.762 mm) fails; W-02 (height <= 10 x thickness) fails."""
import cadquery as cq
L, W, H, WALL = 60, 40, 30, 0.5
pocket = (cq.Workplane("XY").rect(L - 10, W - 5 - WALL).extrude(25).edges("|Z").fillet(3)
          .translate((0, (W - (W - 5 - WALL)) / 2 - WALL, H / 2 - 25)))
part = cq.Workplane("XY").box(L, W, H).cut(pocket)
