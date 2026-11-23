import cadquery as cq

# Converted from a CADENA-RL program. Units: mm (normalized frame x 0.5, then moved to the original position).
r = None

# step 1: revolve
b = cq.Workplane('YZ').workplane(offset=0).sketch().segment((10.0, -15.0), (10.0, 15.0)).segment((22.0, 15.0)).segment((22.0, -7.0)).segment((50.0, -7.0)).segment((50.0, -15.0)).close().assemble().finalize().revolve(360, (0, 0), (0, 1))
r = b if r is None else r.union(b)

# step 2: hole
c = cq.Workplane('XY').workplane(offset=-15).sketch().push([(-38.0, 0.0)]).circle(3.5).finalize().extrude(8)
c = c.union(cq.Solid.extrudeLinear(c.faces('<Z').val().outerWire(), [], cq.Vector(0, 0, -5)))  # extend cutter past the surface
r = r.cut(c)

# step 3: hole
c = cq.Workplane('XY').workplane(offset=-15).sketch().push([(-19.0, -33.0)]).circle(3.5).finalize().extrude(8.25)
c = c.union(cq.Solid.extrudeLinear(c.faces('<Z').val().outerWire(), [], cq.Vector(0, 0, -5)))  # extend cutter past the surface
r = r.cut(c)

# step 4: hole
c = cq.Workplane('XY').workplane(offset=-15).sketch().push([(38.0, 0.0)]).circle(3.5).finalize().extrude(8.25)
c = c.union(cq.Solid.extrudeLinear(c.faces('<Z').val().outerWire(), [], cq.Vector(0, 0, -5)))  # extend cutter past the surface
r = r.cut(c)

# step 5: hole
c = cq.Workplane('XY').workplane(offset=-15).sketch().push([(19.0, -33.0)]).circle(3.5).finalize().extrude(8.25)
c = c.union(cq.Solid.extrudeLinear(c.faces('<Z').val().outerWire(), [], cq.Vector(0, 0, -5)))  # extend cutter past the surface
r = r.cut(c)

result = r.translate((0, 0, 15))
