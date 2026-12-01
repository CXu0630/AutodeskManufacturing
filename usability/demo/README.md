# Demo part: motor mount plate

`motor_mount_rev_a.py` has three common mistakes, each a parameter at the top. `motor_mount_rev_b.py` fixes them. Aluminium, default shop. Checked on pcw-zephyr @ 990f5ed.

| Mistake (rev A) | Cards | Fix (rev B) |
| --- | --- | --- |
| `BOLT_EDGE = 3.25`: corner bolt holes leave 0.5 mm of wall | H-06.1 HIGH (4 places) | `BOLT_EDGE = 8.0` |
| `POCKET_CORNER_R = 0.5`: sharp inside corners in an 8 mm deep pocket | F-02.2, F-03, F-04 MEDIUM (4 places each) | `POCKET_CORNER_R = 4.0` |
| `SENSOR_D = 2.0`: Ø2 through 16 mm (8×D) | H-04, H-03.2 MEDIUM | `SENSOR_D = 4.0` |

Rev A: 6 issues (1 high). Rev B: 0 issues, "Ready for the shop". Price $11.77 in the GUI for both (the cost model doesn't price corner radii or hole size); quote mode $97 one-off, $24 each for 10.

Avoid in the demo: side holes (garbled H-10.1 "absence out of range" card), and pasting without Build (checks the previous part).
