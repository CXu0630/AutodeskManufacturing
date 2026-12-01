"""Defect (cost, not DFM): a hole on each of the six faces, so six setups.
Expect: no rule failures except maybe advisories; cost: drilling 6 features / 6 clamps, a high price for a simple part."""
import cadquery as cq
part = cq.Workplane("XY").box(40, 40, 40)
for sel in (">Z", "<Z", ">X", "<X", ">Y", "<Y"):
    part = part.faces(sel).workplane(centerOption="CenterOfBoundBox").hole(6, 10)
