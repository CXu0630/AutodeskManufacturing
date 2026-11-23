# Ground-truth CadQuery source (cadena-cadquery-conversion/test_parts.py)
    def plate_4_holes():
        return W("XY").box(80, 50, 6).faces(">Z").workplane().rect(64, 34, forConstruction=True).vertices().hole(6)
