# Motor mount plate: holds a NEMA 17 stepper in a pocket, with a position-sensor
# pin hole beside it. Aluminium 6061.
import cadquery as cq

# --- design parameters (mm) ---
L, W, T = 100, 70, 16             # plate
POCKET = 46                       # square motor pocket
POCKET_DEPTH = 8
POCKET_CORNER_R = 0.5             # inside corners of the motor pocket
BOLT_D = 5.5                      # M5 clearance, 4 mounting holes
BOLT_EDGE = 3.25                  # bolt centre to plate edge
SENSOR_D = 2.0                    # sensor pin hole, through the plate

plate = cq.Workplane("XY").box(L, W, T)

# motor pocket, centred, from the top
plate = (plate.faces(">Z").workplane().rect(POCKET, POCKET).cutBlind(-POCKET_DEPTH)
         .edges("|Z and (not(<X or >X or <Y or >Y))").fillet(POCKET_CORNER_R))

# NEMA 17 bolt pattern (31 mm square) through the pocket floor
plate = plate.faces(">Z").workplane().rect(31, 31, forConstruction=True).vertices().hole(3.4)

# four mounting holes near the corners
bx, by = L / 2 - BOLT_EDGE, W / 2 - BOLT_EDGE
plate = plate.faces(">Z").workplane().pushPoints([(bx, by), (-bx, by), (bx, -by), (-bx, -by)]).hole(BOLT_D)

# sensor pin hole between the pocket and the +X edge
plate = plate.faces(">Z").workplane().center(38, 0).hole(SENSOR_D)

part = plate
