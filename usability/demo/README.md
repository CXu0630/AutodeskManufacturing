# Demo part: motor mount plate

`motor_mount_rev_a.py` has three common mistakes, each a parameter at the top. `motor_mount_rev_b.py` fixes them. Aluminium, default shop. Checked on pcw-zephyr @ 990f5ed.

| Mistake (rev A) | Cards | Fix (rev B) |
| --- | --- | --- |
| `BOLT_EDGE = 3.25`: corner bolt holes leave 0.5 mm of wall | H-06.1 HIGH (4 places) | `BOLT_EDGE = 8.0` |
| `POCKET_CORNER_R = 0.5`: sharp inside corners in an 8 mm deep pocket | F-02.2, F-03, F-04 MEDIUM (4 places each) | `POCKET_CORNER_R = 4.0` |
| `SENSOR_D = 2.0`: Ø2 through 16 mm (8×D) | H-04, H-03.2 MEDIUM | `SENSOR_D = 4.0` |

Rev A: 4 cards, 2 high (the R0.5 corners are also tighter than the shop's smallest cutter, Ø3: TOOL-04). Rev B: 0 issues, "Ready for the shop". GUI quote with the default shop: rev A $80.52 one-off, $23.10 each for 10; rev B $79.69 and $22.27 (the R4 corners need a Ø6 finishing pass instead of a Ø3).

Avoid in the demo: side holes (garbled H-10.1 "absence out of range" card), and pasting without Build (checks the previous part).

## Settings to import

Step 1, Design intent → **Import settings…** (made by `make_settings.py`; re-run it after changing the part):

| File | Holds |
| --- | --- |
| `motor_mount-settings.json` | Brief (NEMA 17 mount, frame rail, qty 25, aluminium), 15 labels and the job shop below. Labels: bottom face datum and pocket floor Position fixed (Locked); the four motor holes Position and Diameter fixed (Locked); the four frame bolts Position fixed (Prefer); the sensor hole Position fixed (Locked) |
| `shop-job-shop.json` | Custom shop: VF-2 class travel, min wall 1.0 mm, Ø3–12 end mills, $95/h machine, $65/h labour, stock prices |
| `shop-techspark.json` | The shared `cmu-techspark` profile (VF-2) with the same rates |

On rev A all 15 labels match exactly. On rev B the motor holes and pocket floor match, the sensor hole matches resized, and the four frame bolts (moved 6.7 mm by the fix) and the bottom datum (its centre shifts with them) show as moved and are left out unless ticked.

Suggested flow: load rev A, import `motor_mount-settings.json`, Check part (Not ready: 2 must-fix, 2 recommended; $20.03 each for 25, rev B $18.78). Paste rev B and answer OK to "a new revision of …?" (it keeps the labels and rev A), Build, Check part (Ready, and Before/After lists what was fixed). Or paste it as a new part and import the settings again to show the label matching: 11 of 15 carry over, the 4 moved frame bolts are named as left behind. To compare a real shop's tools, import `shop-techspark.json` the same way, then open the Machinist view.

