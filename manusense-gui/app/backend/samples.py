"""Sample CadQuery parts with known CNC problems, for the demo.

Top-level UPPERCASE constants are the design parameters. The stub analyzer
reads them, and a suggested fix rewrites one of them.
"""

SENSOR_BRACKET = '''# sample: sensor_bracket
"""Sensor bracket, rev A. Aluminum, 3-axis milled."""
import cadquery as cq

# Overall block (mm)
L, W, H = 80, 50, 20

# Pocket for the sensor board
POCKET_L, POCKET_W = 60, 40
DEPTH = 16        # pocket depth
CORNER_R = 0.5    # inside corner radius
WALL = 1.0        # thinnest side wall

pocket_y = W / 2 - WALL - POCKET_W / 2
pocket = (
    cq.Workplane("XY").rect(POCKET_L, POCKET_W).extrude(DEPTH)
    .edges("|Z").fillet(CORNER_R)
    .translate((0, pocket_y, H / 2 - DEPTH))
)

part = (
    cq.Workplane("XY").box(L, W, H)
    .faces("<Z").workplane()
    .rect(L - 8, W - 12, forConstruction=True).vertices().hole(5)
    .cut(pocket)
)
'''

MOTOR_PLATE = '''# sample: motor_plate
"""Motor mount plate, rev A. Aluminum, 3-axis milled."""
import cadquery as cq

# Plate (mm)
L, W, T = 100, 60, 12

BORE_D = 22          # motor pilot bore
SLOT_L, SLOT_W = 30, 8
SLOT_CORNER_R = 0    # 0 means sharp inside corners
PIN_D = 1.2          # alignment pin hole
SIDE_HOLE = True     # M4 tapped hole on the side face
SIDE_HOLE_D = 3.3

plate = cq.Workplane("XY").box(L, W, T)
plate = plate.faces(">Z").workplane().hole(BORE_D)
plate = (plate.faces(">Z").workplane()
         .rect(80, 40, forConstruction=True).vertices()
         .cboreHole(4.5, 8, 4))

slot = (cq.Workplane("XY").rect(SLOT_W, SLOT_L).extrude(T + 2)
        .translate((-30, 0, -T / 2 - 1)))
if SLOT_CORNER_R > 0:
    slot = slot.edges("|Z").fillet(SLOT_CORNER_R)
plate = plate.cut(slot)

plate = plate.faces(">Z").workplane().pushPoints([(28, 0)]).hole(PIN_D)
if SIDE_HOLE:
    # centred on the side face; a plain workplane() keeps the top face's origin height (z=6), cutting a notch
    plate = plate.faces(">X").workplane(centerOption="CenterOfBoundBox").hole(SIDE_HOLE_D, 10)

part = plate
'''

SAMPLES = {
    "sensor_bracket": {"label": "Sensor bracket · rev A", "code": SENSOR_BRACKET},
    "motor_plate": {"label": "Motor mount plate · rev A", "code": MOTOR_PLATE},
}
