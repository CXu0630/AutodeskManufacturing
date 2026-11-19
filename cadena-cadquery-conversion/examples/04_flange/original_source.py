# Ground-truth CadQuery source (cadena-cadquery-conversion/test_parts.py)
    def flange():
        f = W("XY").circle(50).extrude(8).faces(">Z").workplane().circle(22).extrude(22)
        f = f.faces(">Z").workplane().hole(20)
        return f.faces("<Z").workplane().polarArray(38, 0, 360, 6).hole(7)
