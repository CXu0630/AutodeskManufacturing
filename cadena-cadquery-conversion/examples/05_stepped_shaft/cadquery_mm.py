import cadquery as cq

# Converted from a CADENA-RL program. Units: mm (normalized frame x 0.6, then moved to the original position).
r = None

# step 1: revolve
b = cq.Workplane('YZ').workplane(offset=0).sketch().segment((0.0, -60.0), (0.0, 60.0)).segment((8.1, 60.0)).segment((8.1, 30.0)).segment((15.0, 30.0)).segment((15.0, -20.1)).segment((10.2, -20.1)).segment((9.9, -60.0)).close().assemble().finalize().revolve(360, (0, 0), (0, 1))
r = b if r is None else r.union(b)

result = r.translate((0, 0, 60))
