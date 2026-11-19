import cadquery as cq

# Converted from a CADENA-RL program. Units: mm (normalized frame x 0.4, then moved to the original position).
r = None

# step 1: extrude
b = cq.Workplane('XY').workplane(offset=3).sketch().push([(0.0, 0.0)]).rect(80.0, 50.0).push([(-32.0, -17.0)]).circle(2.8, mode='s').push([(-32.0, 17.0)]).circle(3.0, mode='s').push([(32.0, 17.0)]).circle(3.0, mode='s').push([(32.0, -17.0)]).circle(2.8, mode='s').finalize().extrude(-6)
r = b if r is None else r.union(b)

result = r.translate((0, 0, 0))
