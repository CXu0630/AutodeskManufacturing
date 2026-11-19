# Ground-truth CadQuery source (cadena-cadquery-conversion/test_parts.py)
    def stepped_shaft():
        return W("XZ").polyline([(0, 0), (10, 0), (10, 40), (15, 40), (15, 90), (8, 90), (8, 120), (0, 120)]).close().revolve(360, (0, 0, 0), (0, 1, 0))
