# Example input: a 120 x 80 x 30 mm block (centred on the origin) with
#   - a 60 x 40 x 12 pocket from the top (+z)
#   - four Ø8.5 counterbored through holes from the top
#   - a 40 x 10 x 8 slot in the +x end face
#   - two Ø10 x 20 holes in the -y side (tapped M10 in the drawing)
import cadquery as cq

block = cq.Workplane("XY").box(120, 80, 30)
pocket = cq.Workplane("XY").workplane(offset=15 - 12).rect(60, 40).extrude(12)
slot = cq.Workplane("YZ").workplane(offset=60 - 8).slot2D(40, 10).extrude(8)
side = (cq.Workplane("XZ").workplane(offset=40)          # XZ normal is -y; offset moves to y = -40
        .pushPoints([(-40, -5), (40, -5)]).circle(5).extrude(-20))

result = block.cut(pocket).cut(slot).cut(side)
result = (result.faces(">Z").workplane(origin=(0, 0, 15))
          .pushPoints([(-50, -30), (50, -30), (-50, 30), (50, 30)])
          .cboreHole(8.5, 14, 8))
