# Conversion examples (2026-11-18)

Three parts from [`test_parts.py`](../test_parts.py), each converted by [`to_cadquery.py`](../to_cadquery.py). `00_plate_4_holes` is also the canned result returned by test jobs (`--test`). Every folder has:

| File | What it is |
| --- | --- |
| `original.step` / `original.stl` | **Input:** the file that was converted, as uploaded |
| `original_source.py` | The CadQuery that generated that input ([`test_parts.py`](../test_parts.py)) |
| `cadena_program.py` | CADENA-RL's raw output: the `cadgen` DSL in its normalized frame (largest dimension ≈ 200) |
| `cadquery_mm.py` | **Output:** the converted plain CadQuery in mm. Runs with only `cadquery` installed |
| `report.json` | Scale and centre used, emitted-vs-DSL mismatch, volume, bounding box, deviation from the original |
| `cadena_render.png` | CADENA's render of its final reconstruction |

| Part | Ops | Converted vs CADENA | Volume (mm³) converted / original | Max deviation | Notes |
| --- | --- | --- | --- | --- | --- |
| `00_plate_4_holes` | 1 extrude | identical | 23,365 / 23,322 | 0.20 mm | 80×50×6 plate exact; two holes 5.6 mm instead of 6 |
| `05_stepped_shaft` | 1 revolve | identical | 54,259 / 53,919 | 0.21 mm | Radii 8.1 / 15 / 10.2 vs true 8 / 15 / 10 |
| `04_flange` | 1 revolve + 4 holes | identical | 85,627 / 84,976 | 3.9 mm | Found 4 of the 6 bolt holes; size (7 mm) and bolt circle (Ø76) are right |

"Identical" means the emitted CadQuery and CADENA's own runtime build the same solid (symmetric-difference volume 0). Differences from the original are CADENA's reconstruction errors, not conversion errors. The flange is the case IoU hides: IoU 0.992, but two bolt holes are missing, which the 3.9 mm max deviation exposes.
