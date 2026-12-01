"""Control: no intentional defects. Aluminium plate, 4 through holes, one pocket with R4 corners.
Expect: no hard (shall) failures; cost: 1 milling + 1 drilling clamp from +Z."""
import cadquery as cq
pocket = cq.Workplane("XY").rect(40, 30).extrude(6).edges("|Z").fillet(4).translate((0, 0, 7.5 - 6))
part = (cq.Workplane("XY").box(80, 60, 15)
        .faces(">Z").workplane().rect(64, 44, forConstruction=True).vertices().hole(6.6)
        .cut(pocket))
