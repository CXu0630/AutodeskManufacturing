# GUI test parts (intentional defects)

Paste a file's code into the GUI (Designer → Part & intent), material aluminium, default shop, then Check & fix.
Run on pcw-zephyr @ 990f5ed; `results.json` holds every report from `/api/analyze`.

| Part | Intended defect | Expected | Got | Cost (rule) |
| --- | --- | --- | --- | --- |
| 00_clean_plate | none (control) | no issues | 0 issues; only person-judgment items | $11.24, m1/1 d4/1 |
| 01_sharp_corners | R0 pocket, R0.3 slot | F-01, F-02.1 | F-01, F-02.1 (+F-03, F-04) ✓; same-title cards listed twice (pocket and slot) | $6.15 |
| 02_thin_wall | 0.5 mm wall, 25 mm tall | W-01.1, W-02 | W-01.1, H-06.1 ✓; W-02 only as a person item (low-confidence geometry) | $5.97 |
| 03_deep_narrow_pocket | 8 mm slot, 45 mm deep | depth/width | P-01.2, F-07, P-02 ✓ (45/8 = 5.6, so P-01.1's 6× passes) | $6.00 |
| 04_small_deep_hole | Ø2 × 30 blind, Ø1 | H-04, H-03.1 | H-03.1, H-04 ✓ (+H-11) | $5.06 |
| 05_hole_near_edge | 0.4 mm to wall; hole broken by edge | H-06.1, H-05.2 | H-06.1, H-05.2 ✓ (+H-05.1) | $6.81 |
| 06_angled_hole | hole at 30° | H-07.1 | H-07.1, A-03, U-01 ✓ | $10.88, m1/1 d1/1 |
| 07_narrow_gap | fins 1.0 mm apart | P-07.3 | P-07.3 only as a person item (assumption rule); P-01.1 high on the gap ✓ | $5.94 |
| 08_undercut | closed T-slot | U-01 | U-01 ✓; F-01 ×10 on the hidden slot's edges | $5.94, m1/1: the cost model prices it as one +Z pocket, no T-slot cutter |
| 09_six_sides | a hole on every face | cost only | 1 advisory (H-03.2); cost 6 drilling clamps ✓ | $14.21, d6/6 |

Observations to pass on:
- Validator: every intended hard defect is caught. W-02 and P-07.3 go to the person list rather than cards, by design.
- GUI: findings with the same title on two features show as two identical-looking cards (01).
- Cost model: undercuts and special tools aren't priced (08); known limitation (DFM effort not priced).
- First version of 08 (T-slot open at both ends) gave no U-01, correctly: it's reachable from the open end.
