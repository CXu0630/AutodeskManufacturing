# Synthetic training data for the cost model

The trained B-rep model ([`cost-model.md`](cost-model.md)) needs far more labelled parts than FabriCAD's 30 preview samples, and the 1k release may not arrive in time. `cost-model/synth.py` generates parts whose labels are known by construction. It writes graphs in `dataset.py`'s format, so `train.py` trains on them unchanged.

**Status:** prototype. It generates box and turned parts, matched to FabriCAD's preview distribution and clamp convention. One model has been trained, on 1k box-only parts from an earlier version (results below).

## Usage

```
cd cost-model
../.venv/bin/python synth.py OUT_DIR --n 1000 --workers 8 [--seed 0] [--touch 0.1] [--timeout 300]
../.venv/bin/python train.py --data OUT_DIR --out runs/synth
../.venv/bin/python synth.py OUT_DIR --compare data/graphs/preview   # face make-up per type vs FabriCAD
```

**Run `--compare` after any template change.** For each feature type it prints the share of each face make-up (e.g. `cone1 cyl2 plane1`) in FabriCAD's graphs and in the generated ones. Every template error found so far shows up there.

About 2.3 s per part per core on a laptop: 1,000 parts in 5 min on 8 cores, 10k in about 50 min. Under 1% of attempts are rejected (a later cut erased a feature's faces). Part `i` uses seed `seed + i`, so a run is reproducible. A part that takes longer than `--timeout` seconds is counted as lost.

## How a part is made

1. **Stock:** material is steel or aluminium, 50/50.
   - **Box** (73%): sides from FabriCAD's steps (50–300 mm, every 50); 10% are 20 mm plates.
   - **Turned shaft** (27%, FabriCAD's 8 of 30): a cylinder 250–500 mm long and 40–90 mm across, along +z from z = 0, turned to 3–6 sections joined by shoulders (half), short 2–10 mm cones or long tapers over 30–80% of a section. As in `dataset.py`, the turned shaft is the "before" state: turning isn't labelled, only what's milled and drilled afterwards. A shaft gets:
     - drilling (7 in 8): 1–2 centred holes in the end faces, countersunk or counterbored, never threaded, 0.7–1.1 × bore deep, as in FabriCAD;
     - milling (6 in 8): one keyway slot from +x, 0.12–0.2 × diameter + 3 mm wide and 0.1–0.2 × diameter deep.
2. **Features on boxes** (distributions from FabriCAD's preview, see Matching FabriCAD):
   - each process is present with FabriCAD's frequency, and its feature count is drawn from FabriCAD's counts per step;
   - milling features land on any of the 6 faces, while holes share 1–4 faces;
   - types are drawn with FabriCAD's frequencies plus 3, so rare types still appear: 12 milling types, 5 hole types (table below);
   - holes are as deep as FabriCAD's: 5–5.5 × bore (threaded 4.6–5), fit holes 1.7–5.5 ×. Plain counterbored and countersunk holes on boxes are always through, fit holes 71% of the time, threaded holes never (FabriCAD: no bottom face). A hole at least as deep as the part goes through;
   - rectangular pockets are closed (2 in 15), open at one edge (8 in 15) or at a corner (5 in 15), as FabriCAD's are;
   - each feature gets up to 10 placement attempts.
3. **Each cut is kept only if:**
   - it removes material (≥ 1 mm³);
   - it doesn't overlap an earlier feature;
   - the part stays one solid;
   - it stays 2 mm clear of earlier features. A `--touch` share (default 0.1) may touch them: touching features merge into one removed region, which the rule estimator counts as one feature.
4. **Face labels:** each face of the final part belongs to the feature whose removed volume it bounds. That gives `face_type`, `face_inst` and `face_dir`, as in `dataset.py`. A part is rejected if any feature is left with no faces.
5. **Process labels:**
   - One milling step and one drilling step.
   - `clamps` follow FabriCAD's convention (`fabricad_clamps`). Drilling: one per distinct direction. Milling: distinct directions plus an offset drawn from FabriCAD's (−1, 0, +1, +2 with weights 2, 7, 7, 2), between 1 and the number of features.
   - The tool is the largest one no wider than the feature, as FabriCAD picks it.
   - Cutting time = volume / removal rate, and the step price comes from `pricing.step_price`.
   - Threaded holes have thread size = bore (FabriCAD: Ø11 → M11).
6. **Rule baseline:** `estimate.py` runs on the same part, as in `dataset.py`.

**Directions are labelled as `dataset.py` labels FabriCAD's:** the feature's largest opening (`approach.primary(openings(before, after))`), measured on the cut, not the face the tool entered from. The two differ for corner steps and edge shoulders, which are open on 2–3 sides: the entry face is the largest opening only 33–50% of the time for those types, and 92–100% for the rest. Clamps are counted from these directions too, as FabriCAD's convention was measured that way.

## Feature templates

Shapes were checked against FabriCAD's descriptions and the preview's per-feature geometry (removed volume and bounding box of each `substep_*.STEP`).

| Type | Template | Check against FabriCAD |
| --- | --- | --- |
| `rect_pocket` | Rectangle, sharp vertical corners, closed or open on 1–2 sides | Exact: 64 × 74 × 40 = 189,440 mm³. Face make-up matches (3, 4 or 5 planes) |
| `rect_corner_step` | Rectangle at a face corner | Exact: L1 × L2 × depth |
| `tri_corner_step` | Right triangle at a corner | Exact: L1 × L2 / 2 × depth |
| `rounded_corner_step` | Quarter disc at a corner | Exact: π R² / 4 × depth |
| `through_shoulder` | Full-length step along an edge | Exact: L × W × depth |
| `through_slot_step` | Full-length slot across a face | Exact: L × W × depth |
| `hex_pocket` | Hexagon, `D` across corners | Exact |
| `hole_fit` | Flat-bottomed bore | Exact: π r² × depth. Depth/bore from the descriptions: box holes 5–5.5 (fit 1.7–5.5), shaft holes 0.7–1.1 |
| `oring_groove` | Annulus | Shape matches (2 planes, 2 cylinders). Groove width is sampled; FabriCAD's isn't stated |
| `slot` | Narrow obround (6–25 mm) | Shape matches. Length isn't in the description |
| `rounded_pocket` | Wide obround (20–60 mm) | Approximate: FabriCAD's end arcs are wider than half the width (volume within ~6%) |
| `through_shoulder_chamfer` | Edge shoulder with one inclined wall | Shape matches (6 planes); wall angle is sampled |
| `through_shoulder_chamfer2` | Groove with both walls inclined | Approximate: FabriCAD's preview examples are mixed up with neighbouring features |
| `hole_cbore`, `hole_cbore_thread` | Bore + counterbore Ø 1.6 d | Approximate: preview Ø20 has a Ø32 counterbore |
| `hole_csk`, `hole_csk_thread` | Bore + 45° countersink to Ø 1.6 d, below a 0.5–1 mm cylindrical lip at Ø 1.6 d | Matches preview Ø20 → Ø32 and Ø17 → Ø27.2. The lip is FabriCAD's (cone 693 mm² = Ø32 → Ø20 at 45°, lip 80 mm² ≈ 0.8 mm) |

## Matching FabriCAD

Measured on the 30 preview samples (`approach.openings` gives each feature's direction):

- **Clamps vs directions.**
  - Drilling: clamps = distinct directions in 25 of 28 steps.
  - Milling, steps with 2+ features: clamps − distinct directions is 0 in 7 steps, +1 in 7, +2 in 2 and −1 in 2, never more than the number of features. This is FabriCAD's habit, so a model trained on it learns FabriCAD's convention, not a property of the part. FabriCAD's directions were measured from openings, which are ambiguous for features open on several sides, so part of that offset may be measurement noise.
- **Features per step:** milling 1 (6 steps) or 3–7 (18); drilling 1–7, mostly 4–5.
- **Directions:** milling features spread over 3–5 faces; drilling uses 1–2 faces, rarely 3–4.
- **Types:** dominated by threaded holes (60) and rectangular pockets (29). Hex pockets appear once.

## Results so far (1,000 parts, `--touch 0.1`)

| | Milling | Drilling |
| --- | --- | --- |
| Parts with the process | 813 | 922 |
| Features per step | 1 (200), 3–7 (612), mostly 4–6 | 1–7, mostly 4–5 |
| Clamps | 1–7, mostly 3–5 | 1–4, mostly 1–2 |
| Rule estimator, features exact | 72% | 86% |
| Rule estimator, clamps exact (±1) | 50% (84%) | 77% (96%) |

On FabriCAD the rule gets 15/16 milling and 23/25 drilling feature counts exact, and 11/16 milling clamps (not welded). Generated parts are more crowded, so more features touch and merge. A 6-epoch smoke run on an earlier 195-part set trained without changes to `train.py`.

## First training run (`synth-1k-v1`)

Trained on 993 generated box parts (before turned shafts were added) (793 train, 200 synthetic validation), 300 epochs on Modal's L4 (7 min), best at epoch 200. Tested on FabriCAD's 27 non-welded preview graphs (`--test`), never trained on.

| | Synthetic val: model | Synthetic val: rule | FabriCAD box (19): model | FabriCAD box (19): rule | FabriCAD turned (8): model |
| --- | --- | --- | --- | --- | --- |
| Milling features exact | 90% | 73% | 100% | 90% | — |
| Milling clamps exact | 57% | 52% | 70% | 50% | — |
| Drilling features exact | 88% | 88% | 83% | 100% | — |
| Drilling clamps exact | 96% | 79% | 83% | 89% | — |
| Price error, median / max | 3% / 25% | 5% / 94% | 0% / 15% | 0% / 15% | up to 166% |
| Face type accuracy (machined faces) | 79% | — | 57% | — | — |
| Face direction accuracy | 98% | — | 87% | — | — |

- **On box parts the model transfers.** It beats the rule on milling clamps, the main price driver, and ties it on price. Nineteen parts is too few to call it better.
- **On turned parts it fails.** FabriCAD's 8 worst graphs are exactly its 8 cylinder-stock parts (turned, then milled or drilled), where the rule is exact. The generator made no cylinders then. Turned shafts are now generated, and the rule estimator agrees with their labels on 20 of 20 test parts, as it does on FabriCAD's.
- **Second run (`synth-v2-1k`, 996 parts including 285 shafts):** on FabriCAD's turned parts the price error fell from 73% / 166% (median / max) to 22% / 38%; the rule is 0% / 15%. Two template errors remained, both since fixed: shaft holes were 1.5–5 × bore deep where FabriCAD's are 0.7–1.1 ×, and tapers were all short. On box parts it was about the same as v1.
- **Third run (`synth-v3-1k`, 995 parts, corrected hole depths and tapers):**

  | FabriCAD | Box (19): v3 | Box: rule | Turned (8): v3 | Turned: rule |
  | --- | --- | --- | --- | --- |
  | Milling features / clamps exact | 90% / 80% | 90% / 50% | 83% / 83% | 100% / 100% |
  | Drilling features / clamps exact | 83% / 89% | 100% / 89% | 17% / 50% | 83% / 83% |
  | Price error, median / max | 1% / 8% | 0% / 15% | 8% / 38% | 0% / 15% |
  | Face type accuracy | 66% | — | 59% | — |

  On box parts it beats the rule on milling clamps and on the worst price. On shafts it now finds the holes' faces, but splits one countersunk hole into 2–3 features (same-feature edges too uncertain). The count head is closer (1.5–1.7 holes for 2).
- **Learning curve, first point (`synth-v3-3k`, 2,982 parts):** better on synthetic parts (face type 94% vs 86%), worse on FabriCAD (box face direction 72% vs 88%, turned price median 32% vs 8%). More data taught the generator's conventions more firmly, and one of them was wrong: directions were labelled by entry face, not largest opening. Fixed; the 1k/3k/10k curve is being rerun on the corrected labels. FabriCAD's 27 test graphs give noisy numbers between evaluations (price max moves 0.25–1.06 within one run), so compare runs on face-level metrics first.
- **Corrected labels (`synth-v4-1k`, `synth-v4-3k`):** face direction on FabriCAD now improves with data (box 78% → 87%, turned 85% → 92%), but counts and price stayed below the rule (all 27 graphs, count head: drilling features 46% / 21% vs rule 96%). Cause: countersunk holes. Their FabriCAD faces were predicted "not machined" (95 faces), while counterbores were near perfect. `--compare` then showed four template errors: no countersink lip, plain holes blind instead of through, and rectangular pockets closed instead of open at an edge or corner. All fixed; the 10k set is being regenerated.
- **Seed noise (`synth-v4-1k` with seeds 0 and 1, same data):** on FabriCAD's 27 graphs, face-level metrics move 4–8 points between seeds (face direction 79% / 83%, face type 52% / 45%), but count and price metrics move up to 50–70 points (count head, drilling features: 46% / 12%; on the 8 turned graphs 83% / 17%). Differences between single runs on counts or price mean nothing. Compare face-level metrics, and train each configuration with several seeds.
- **Face types transfer poorly** (79% → 57%). The templates are FabriCAD's shapes, not its exact proportions.
- **v5 (hole and pocket templates matched by `--compare`), seed 0, on FabriCAD's 27 non-welded graphs:**

  | | 1k | 3k | 10k | rule |
  | --- | --- | --- | --- | --- |
  | machined face type | 86% | 87% | 71% | – |
  | face direction | 89% | 91% | 94% | – |
  | milling features / clamps exact | 75% / 56% | 100% / 62% | 88% / 69% | 94% / 69% |
  | drilling features / clamps exact | 83% / 92% | 88% / 83% | 92% / 83% | 96% / 88% |
  | price error max | 32% | 18% | 82% | 15% |

  Matching face make-up lifted face type from about 50% to 86%. Direction improves with data; face type at 10k drops 15 points, beyond seed noise, so the extra synthetic data may push the model away from FabriCAD's proportions. The rule estimator is still as good or better on counts and price (16 milling, 24 drilling steps: one step is 4–6 points).
- **v5 seeds 0, 1, 2 at 3k and 10k** (FabriCAD test):

  | | 3k | 10k |
  | --- | --- | --- |
  | machined face type | 87 / 87 / 85% | 71 / 76 / 81% |
  | face direction | 91 / 91 / 93% | 94 / 93 / 93% |
  | milling features / clamps exact | 100 / 88 / 81%, 62 / 62 / 69% | 88 / 94 / 88%, 69 / 62 / 69% |
  | drilling features / clamps exact | 88 / 88 / 75%, 83% all | 92 / 88 / 88%, 83 / 88 / 79% |
  | price error max | 18 / 84 / 124% | 82 / 84 / 82% |

  The face-type drop at 10k is real (about 10 points, every seed); direction gains 1–2 points. Counts show no difference between sizes and none beats the rule estimator. The 18% worst price error of 3k seed 0 was luck: most runs have one part off by 80% or more. Train on about 3k parts until the templates match FabriCAD's proportions more closely.
- **The large price errors are two cheap shafts** (samples 14 and 15: price 5, one keyway, no drilling). Any invented drilling step doubles their price. Sample 15's solid has a sealed internal void (two shells) shaped like a groove, which the model reads as a countersunk hole: a FabriCAD geometry defect, not a template gap. On sample 14 the model calls the plain convex end section of the shaft a threaded hole; synthetic shafts almost always have holes in their ends. The rule estimator gets both right.

## Not generated yet

- welding;
- features on faces created by earlier features (e.g. a hole in a pocket wall);
- features not aligned with the axes.

## Validation plan

- Train on synthetic parts, validate on a synthetic hold-out.
- Test on FabriCAD's 36 preview graphs, never trained on. They're an independent generator, so they measure how well the model transfers, and they're the only test of the full price.
- Compare with the rule estimator on both.

## Pitfalls

- **The rule estimator merges touching features.** Without a clearance check it got only 31% of milling feature counts right on generated parts, against 84% with it. That's an estimator limit (connected removed regions), not a generator bug.
- **Parallel booleans crash at random.** CadQuery runs every boolean on OpenCascade's thread pool. On macOS those threads have small stacks, and some curved-surface intersections overflow them: the worker dies with SIGBUS, and a re-run of the same seed succeeds. `approach.py` makes CadQuery run booleans on the calling thread. Results are unchanged.
- **A crashed pool worker hangs `imap`.** The pool replaces the worker but never returns its task, so `synth.py` waits on each part with a timeout and recycles workers every 20 parts.
- **Don't edit `synth.py` while a run is going.** Workers restart every 20 parts by re-importing it from disk (macOS uses spawn), so later parts would come from the new code, on a different random stream: a mixed, unreproducible dataset. Stop the run, edit, regenerate.
- **Shaft holes must be shallow.** Through holes from both ends of a 400 mm shaft met in the middle, and the rule estimator counted the pair as one hole.
- **Compare face make-up per type, not only volumes.** Volumes and bounding boxes matched for countersinks, but FabriCAD's have a 0.8 mm lip (one extra face), and the model missed nearly all of them. `--compare` shows this in seconds.
- **Label with the same function as the test set.** Entry-face directions looked like ground truth, but FabriCAD's labels come from measured openings. A model trained on 3k parts got worse on FabriCAD than one trained on 1k, because it learned the other convention more firmly.
- **Match proportions, not just shapes.** A model trained on shafts with 1.5–5 × deep holes and 2–10 mm tapers missed FabriCAD's shallow end holes (0.7–1.1 ×) entirely, and called a long taper an O-ring groove. Measure FabriCAD's proportions (descriptions, preview geometry) before adding a template.
- **Tool solids extend 1 mm past the stock surface** (`PAD`), so cuts never share a face with the stock. Coplanar booleans fail or leave slivers.
