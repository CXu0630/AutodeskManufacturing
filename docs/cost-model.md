# Cost model: FabriCAD analysis

Code in `cost-model/`. Goal: predict machining operation counts from geometry and turn them into a price. So far this covers the data loader and an analysis of how FabriCAD prices a step. No model is trained yet; the plan is in [`system-proposal.md`](system-proposal.md).

## Data

[FabriCAD](https://github.com/cimtt-kiel/FabriCAD): synthetic parts with process plans, generated from Markov chains over real work plans. License CC BY-NC 4.0; our use is cleared. The repo's 30 preview samples have the same format as the 1k-detailed release (requested, pending). The 10k/50k/100k releases have only the plan and the final STEP, with no per-step time or cost breakdown.

```
git clone --depth 1 https://github.com/cimtt-kiel/FabriCAD.git cost-model/data/FabriCAD   # gitignored
```

Format reference: `cost-model/data/FabriCAD/data/README.md`. Check it with `python -I cost-model/data/FabriCAD/scripts/validate_preview.py --data-dir cost-model/data/FabriCAD/data/preview` (30/30 pass).

## Code

| File | What it does |
| --- | --- |
| `fabricad.py` | Standard-library loader: `load_all()` returns `Sample` (material, stock, steps). Each `Step` has its process (in English), features, time and cost breakdowns, and `clamps` |
| `approach.py` | For each milling or drilling feature, computes the removed volume (previous state − substep STEP) and its openings, i.e. the directions the tool can enter from. `python approach.py` compares clamp counts with those directions |

Run with the repo venv (CadQuery 2.5.2) from `cost-model/`. A full pass over the preview takes about a minute.

## How FabriCAD prices a step

These were recovered from the preview data and match it to rounding unless a tolerance is given.

| Process | Time [min] | Cost [EUR] |
| --- | --- | --- |
| Milling | `op + 5 + 3·clamps` | `35/h·(5 + 3·clamps) + 60.78/h·op` |
| Turning | `op + 5 + 3·clamps` | `35/h·(5 + 3·clamps) + 60.77/h·op` |
| Drilling | `op + 5 + 3·clamps + 10 s` | `30/h·time + (2.11 or 2.90)/h·op` (machine rate depends on the press) |

- Milling: `op = Σ feature time + 0.25 + 0.18·n_features`, within 0.025 min. Feature time is `volume / ZSV`, and ZSV depends on the tool diameter.
- Drilling: `op = Σ feature time + thread time + fit time + 10 s`, exact.
- Setup and clamping dominate: they take about 88% of a milling or drilling step's time and 83–99% of its cost. **The clamp count is the number that matters.** Each clamp is a fixed 3 minutes.
- Welding, grinding and inspection follow other rules and are not modelled; for CadQuery parts only the subtractive steps are relevant.

## Clamps vs. approach directions

The primary direction of a feature is the opening with the largest area (for a through hole, the counterbore side).

| Process | Steps | clamps = distinct primary directions | clamps = fewest directions that cover all features |
| --- | --- | --- | --- |
| Drilling | 28 | 25 | 21 |
| Milling | 24 | 16 | 6 |

- Drilling: clamps are effectively one per primary drilling direction.
- Milling: the generator uses about one clamp per placement face, ±1. It never uses more clamps than features, and usually more than an efficient machinist would. A 5-feature step typically gets 4–5 clamps where 2–3 directions would do. Features that open on 2–3 sides (pockets at an edge, corner steps, rounded quarter steps) make the placement face ambiguous, and that explains the misses.
- So FabriCAD labels teach the generator's own setup rule. Whether real shops behave like `min_cover` or like the generator is a question for the machinist-verified set.

## Pitfalls

- **Tool exchanges is not a usable target.** It is always 1 for milling and drilling, whatever tools are used. Only in turning does it equal the number of tools.
- **Probe on the exact surface, not on the mesh.** A tessellation point on a curved face sits up to the mesh deflection (0.1 mm) inside the surface, so walls look like openings. `_point_on` projects onto the surface. This bug roughly doubled the number of directions per feature.
- **Face centroids can fall outside the face.** For example, an O-ring groove's annulus has its centroid in the hole. Use a point on a mesh triangle, then project it.
- Box stock is centred on the origin with L×W×H along x, y and z. Cylinder stock (`Abmaße` of 2 values, length × diameter) runs along +z from z = 0. Only the delivery step's volume confirms the stock; there is no stock STEP file.
- `Kosten[($)]` is in EUR. CSVs use `;` separators, the tool column header has a leading space, and `-` means not applicable.
- After welding, the part is a multi-solid compound. Some milling features after a welding step show no openings (`''` in the output). This only happens on welded samples, and the cause hasn't been investigated.
