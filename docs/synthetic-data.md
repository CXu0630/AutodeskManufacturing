# Synthetic training data for the cost model

The trained B-rep model ([`cost-model.md`](cost-model.md)) needs far more labelled parts than FabriCAD's 30 preview samples, and the 1k release may not arrive in time. `cost-model/synth.py` generates parts whose labels are known by construction. It writes graphs in `dataset.py`'s format, so `train.py` trains on them unchanged.

**Status:** prototype. It generates valid parts and trains end to end. The distribution is not yet tuned to FabriCAD, and the clamp convention is undecided (see Open decisions).

## Usage

```
cd cost-model
../.venv/bin/python synth.py OUT_DIR --n 1000 --workers 8 [--seed 0] [--touch 0.1]
../.venv/bin/python train.py --data OUT_DIR --out runs/synth
```

About 1.5 s per part per core on a laptop, so 10k parts take about 30 min on 8 cores. About 3% of attempts are rejected (a later cut erased a feature's faces). Part `i` uses seed `seed + i`, so a run is reproducible.

## How a part is made

1. **Stock:** a box with sides from FabriCAD's steps (50–300 mm, every 50); 10% are 20 mm plates. Material is steel or aluminium, 50/50.
2. **Features:** for each process, up to 7 features cut from 1–6 randomly chosen faces of the stock. Milling picks from the 12 FabriCAD milling types, drilling from the 5 hole types (table below).
3. **Each cut is kept only if:**
   - it removes material (≥ 1 mm³);
   - it doesn't overlap an earlier feature;
   - the part stays one solid;
   - it stays 2 mm clear of earlier features. A `--touch` share (default 0.1) may touch them: touching features merge into one removed region, which the rule estimator counts as one feature.
4. **Face labels:** each face of the final part belongs to the feature whose removed volume it bounds. That gives `face_type`, `face_inst` and `face_dir`, as in `dataset.py`. A part is rejected if any feature is left with no faces.
5. **Process labels:**
   - One milling step and one drilling step.
   - `clamps` = distinct approach directions per process.
   - The tool is the largest one no wider than the feature, as FabriCAD picks it.
   - Cutting time = volume / removal rate, and the step price comes from `pricing.step_price`.
   - Threaded holes have thread size = bore (FabriCAD: Ø11 → M11).
6. **Rule baseline:** `estimate.py` runs on the same part, as in `dataset.py`.

The approach direction is the outward normal of the face the tool entered from: known exactly, never inferred.

## Feature templates

Shapes were checked against FabriCAD's descriptions and the preview's per-feature geometry (removed volume and bounding box of each `substep_*.STEP`).

| Type | Template | Check against FabriCAD |
| --- | --- | --- |
| `rect_pocket` | Closed rectangle, sharp vertical corners | Exact: 64 × 74 × 40 = 189,440 mm³ |
| `rect_corner_step` | Rectangle at a face corner | Exact: L1 × L2 × depth |
| `tri_corner_step` | Right triangle at a corner | Exact: L1 × L2 / 2 × depth |
| `rounded_corner_step` | Quarter disc at a corner | Exact: π R² / 4 × depth |
| `through_shoulder` | Full-length step along an edge | Exact: L × W × depth |
| `through_slot_step` | Full-length slot across a face | Exact: L × W × depth |
| `hex_pocket` | Hexagon, `D` across corners | Exact |
| `hole_fit` | Flat-bottomed bore | Exact: π r² × depth |
| `oring_groove` | Annulus | Shape matches (2 planes, 2 cylinders). Groove width is sampled; FabriCAD's isn't stated |
| `slot` | Narrow obround (6–25 mm) | Shape matches. Length isn't in the description |
| `rounded_pocket` | Wide obround (20–60 mm) | Approximate: FabriCAD's end arcs are wider than half the width (volume within ~6%) |
| `through_shoulder_chamfer` | Edge shoulder with one inclined wall | Shape matches (6 planes); wall angle is sampled |
| `through_shoulder_chamfer2` | Groove with both walls inclined | Approximate: FabriCAD's preview examples are mixed up with neighbouring features |
| `hole_cbore`, `hole_cbore_thread` | Bore + counterbore Ø 1.6 d | Approximate: preview Ø20 has a Ø32 counterbore |
| `hole_csk`, `hole_csk_thread` | Bore + 45° countersink to Ø 1.6 d | Matches preview Ø20 → Ø32 and Ø17 → Ø27.2 |

## Results so far (200 parts, `--touch 0.1`)

| | Milling | Drilling |
| --- | --- | --- |
| Parts with the process | 171 | 157 |
| Features per part | 1–6, mostly 2–3 | 1–7, spread evenly |
| Clamps (distinct directions) | 1–4, mostly 1–2 | 1–4, mostly 1–2 |
| Rule estimator, features exact | 84% | 97% |
| Rule estimator, clamps exact (±1) | 62% (94%) | 87% (99%) |

On FabriCAD the rule gets milling features 15/16 and drilling 23/25 exact (not welded), so the generated parts are about as separable as FabriCAD's. Clamps differ by design. A 6-epoch smoke run on these 195 graphs trains without changes to `train.py`.

## Open decisions

- **Clamp convention.** FabriCAD uses about one clamp per feature: a 5-feature milling step gets 4–5 clamps where 2–3 directions would do ([`cost-model.md`](cost-model.md), "Clamps vs. approach directions"). The generator labels the minimum, distinct directions. FabriCAD's rates and handling times were calibrated with its own clamp counts, so prices from the minimum come out lower. Choose:
  - **minimum** (physically sensible; the price no longer matches FabriCAD);
  - **FabriCAD's convention** (matches the validated pricing, but the model learns FabriCAD's habit, not a property of the part).
- **Distribution.** FabriCAD's milling steps have 1 or 3–7 features and 3–5 clamps; the generator's peak at 2–3 features. Its mix of types is uniform, while FabriCAD's is dominated by threaded holes and rectangular pockets.
- **Not generated yet:**
  - cylinder stock and turning (8 of 30 FabriCAD parts);
  - welding;
  - features on faces created by earlier features (e.g. a hole in a pocket wall);
  - features not aligned with the axes.

## Validation plan

- Train on synthetic parts, validate on a synthetic hold-out.
- Test on FabriCAD's 36 preview graphs, never trained on. They're an independent generator, so they measure how well the model transfers, and they're the only test of the full price.
- Compare with the rule estimator on both.

## Pitfalls

- **The rule estimator merges touching features.** Without a clearance check it got only 31% of milling feature counts right on generated parts, against 84% with it. That's an estimator limit (connected removed regions), not a generator bug.
- **Tool solids extend 1 mm past the stock surface** (`PAD`), so cuts never share a face with the stock. Coplanar booleans fail or leave slivers.
