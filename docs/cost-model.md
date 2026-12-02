# Cost model

Code in `cost-model/`. It has two routes from a CadQuery part to its machining operations (features, setups/clamps, cutting time) and price, for 3-axis milling and drilling:

- **Rule estimator** (`estimate.py`): geometry rules plus the pricing formulas below. Validated on FabriCAD, and the baseline the model has to beat.
- **Trained model** (`model.py`, `train.py`): a B-rep encoder that learns per-face embeddings, with feature-recognition and count heads. It trains on FabriCAD graphs, locally or on Modal. So far only the 30 preview samples are available; see [Training](#training).

## Data

[FabriCAD](https://github.com/cimtt-kiel/FabriCAD): synthetic parts with process plans, generated from Markov chains over real work plans. License CC BY-NC 4.0; our use is cleared. The repo's 30 preview samples have the same format as the 1k-detailed release (requested, pending). The 10k/50k/100k releases have only the plan and the final STEP, with no per-step time or cost breakdown.

```
git clone --depth 1 https://github.com/cimtt-kiel/FabriCAD.git cost-model/data/FabriCAD   # gitignored
```

Format reference: `cost-model/data/FabriCAD/data/README.md`. Check it with `python -I cost-model/data/FabriCAD/scripts/validate_preview.py --data-dir cost-model/data/FabriCAD/data/preview` (30/30 pass).

### Other datasets (not used)

Checked 2026-11-29 as substitutes while the FabriCAD release is pending. None has clamp or setup labels or costs.

| Dataset | Licence | Contents | Limits |
| --- | --- | --- | --- |
| [MachinePlan-10K](https://zenodo.org/records/21653081) (Purdue/Siemens) | CC BY 4.0 | 10k parts, one 5.2 GB zip. Per part: final STEP, the NX CAM plan in `<part>_operations.json` (operation name and type, tool, cutting and non-cutting time, removed volume), the in-process workpiece after each operation (STL), tool and feed details, G-code | One setup (every operation from +Z, 2.5-axis), carbon steel only, no cost or handling time. Its cutting times are real toolpath times, on a different scale from FabriCAD's volume / removal rate, so they can't feed FabriCAD's formula |
| [MFInstSeg](https://github.com/whjdark/AAGNet) (AAGNet) | Code MIT; data licence not stated | About 60k STEP files with per-face feature class, feature instances and bottom faces | Shape labels only, no process |
| [MFCAD++](https://pure.qub.ac.uk/en/datasets/mfcad-dataset-dataset-for-paper-hierarchical-cadnet-learning-from/) | CC BY | About 60k STEP files, per-face feature class | No instances, no process |

For cost prediction, MachinePlan-10K gives about what a generated dataset would: shape labels (operation type per face, instances, counts). Its CAM cutting times are the one thing a generator can't make, and they're useful only if pricing moves to toolpath-based times.

Zenodo's preview refuses the MachinePlan zip (too many files). To look inside without the full download, fetch the last 6 MB with an HTTP range request (`curl -r`): that holds the zip's file list. Then fetch single files by their offsets.

## Code

| File | What it does |
| --- | --- |
| `predict.py` | Command line: CadQuery script → JSON, with `--model rule`, `untrained` or a checkpoint path. `predict(part, material, model=...)` from Python |
| `estimate.py` | The rule estimator: `estimate(part, material, stock=None, shop=None, threads_mm=None)` |
| `validate.py` | Runs `estimate()` on FabriCAD and compares the results with its labels |
| `examples/bracket.py` | Example input |
| `fabricad.py` | Standard-library loader: `load_all()` returns `Sample` (material, stock, steps). Each `Step` has its process (in English), features, time and cost breakdowns, and `clamps` |
| `approach.py` | Analysis: per-feature openings from consecutive substeps, compared with clamp counts. Also holds the geometry helpers and `segments()` |
| `pricing.py` | Step time and price from counts (`step_price`), tool size, removal rate. No CadQuery dependency; shared by both routes |
| `vocab.py` | Feature types (the 17 FabriCAD types plus `none`, `other_milling`, `other_hole`) and approach directions. No dependencies |
| `dataset.py` | FabriCAD → training graphs (`.pkl`, one per segment): face-adjacency graph with UV samples, plus labels |
| `synth.py` | Synthetic parts → the same graphs, labels known by construction ([`synthetic-data.md`](synthetic-data.md)) |
| `model.py` | `OpsModel` (encoder and heads), `collate` (batching), `decode` (outputs → features and counts). Torch only |
| `train.py` | Training and evaluation against the rule baseline |
| `modal_app.py` | Modal: upload, graph building (CPU), training (GPU), and the hosted prediction API (`cost-api`) |
| `cost_client.py` | Standalone client for the hosted API: STEP or CadQuery script → the same JSON. Standard library only (CadQuery scripts are exported locally, so those need `cadquery`) |

Run with the repo venv (CadQuery 2.5.2) from `cost-model/`. An estimate takes 0.4–2 s per part on a laptop CPU; `validate.py` covers the whole preview in about 50 s (the undercut check is most of it).

## Usage

```
python predict.py examples/bracket.py --material steel --threads 10,10 [--model rule] [--stock 130x90x35] [--shop ../shops/my_shop.yaml] [--out result.json]
```

**Input**
- A CadQuery script that assigns the part to `result` or `part`. It runs in a subprocess with a 60 s timeout. A STEP file also works.
- `--model`: `rule` (default), `untrained` (random weights, for checking the pipeline only), or a `train.py` checkpoint such as `runs/<run>/best.pt` (fetch with `modal volume get`). Learned models need torch.
- `--counts`: for learned models, `decoded` (default: features from face types and same-feature edges, clamps from directions) or `head` (rounded count-head rates).
- `--material`: a material name from the shop profile, or an alias: `steel`, `aluminium` (matched by tag). The trained model accepts only steel and aluminium.
- `--stock`: raw stock L×W×H, centred on the part. Defaults to the part's bounding box.
- `--threads`: nominal sizes of threaded holes. Threads aren't visible in the geometry, so without this every hole is priced as plain.
- `--shop`: a shop profile ([`shop-profile.md`](shop-profile.md)).
- `--quote QTY`: also return a shop quote for a job of QTY parts (below). Materials with no removal rates of their own (Stainless 304, Delrin in the default profile) are priced only in quote mode.

**Output (JSON)**

| Field | Contents |
| --- | --- |
| `steps[]` | One entry per process (`milling`, `drilling`): `features`, `clamps`, `directions` (one clamp per direction), `cut_min`, `time_min`, `cost` and `breakdown` (personnel/machine) in the profile's currency. `minimum: true` marks the floor step |
| `features[]` | One entry per feature: `kind` (`hole`/`milling`), `volume_mm3`, `primary` approach direction, all `directions`, `width_mm`, `depth_mm`, `tool_mm`, `cut_min`, `centroid` |
| Totals | `total_time_min`, `currency`, `total_cost`, `removed_mm3`, `stock_mm` |
| `assumptions[]` | Defaults that were applied, e.g. stock = bounding box, no threads |
| `not_priced[]` | Work this part needs that the price leaves out: undercuts, a turned part priced as milling, or "no machined feature recognised" when the price is the floor. Empty when none |
| `excludes[]` | What the FabriCAD convention never prices: programming, stock material, deburring, special tooling, quantity. Same on every result; show it next to the price |
| USD | `cost_usd` and `breakdown_usd` per step, `total_cost_usd`, and the `usd_rate` used: the profile's (set by hand) or `--usd-rate` |
| `quote` | With `--quote`: `quantity`, `per_piece` and `job_total` (and `_usd`), `per_job` (programming, setup), `per_piece_breakdown` (machining, loading, deburring, material), `clamps`, `times_min`, `stock_mm`, `stock_kg`, `excludes`, `tooling` (per feature: `rough`, `finish`, `drill`, `open_out` tool Ø and minutes), `not_priced` (what the shop's tools can't do) |
| `model` | Which model ran: `kind` (`rule`/`untrained`/`checkpoint`), checkpoint path and size, `counts` |

Learned models return the same `steps[]` and totals. Their `features[]` entries are `type` (a `vocab.py` feature type), `process`, `direction` and `face_ids`: indices into the part's `Shape.Faces()` order. They also return `count_head` (raw rates) and `rule_baseline` (the rule estimator's counts and cost for the same part). Cutting time per process always comes from the rule estimator's geometry, since the model doesn't predict volumes.

Example (`bracket.py`, steel, two M10): milling has 2 features from +z and +x, so 2 clamps, €7.16. Drilling has 6 holes from +z and −y, so 2 clamps, €6.57. Total €13.73, 24.7 min.

## Shop quote

The FabriCAD-convention price (`total_cost`) is per piece, handling-dominated, with no programming or material: right for comparing designs and for validation against FabriCAD, too low as a quote (a one-off came out at $6–14 where a shop asks $60–250). `--quote QTY` adds a quote from the profile's `costing.quote` block ([`shop-profile.md`](shop-profile.md#shop-quote)), from the same operations (rule or learned):

- **Per job:** programming (base + per feature) and setup per clamp, spread over the quantity.
- **Per piece:** cutting time with the shop's own tools (below), loading per clamp, deburring (base + per feature), and stock (bounding box plus allowance, × density × price per kg, at least `material_min`).
- **Tooling** (rule estimator; `pricing.quote_tooling`), from the profile's `tools`, which the GUI sets to the checking shop's:
  - **Roughing:** the largest end mill that fits the narrowest opening the tool enters through (a closed T-slot's 8 mm neck, not its 20 mm groove) and whose `reach_mm` covers the depth. It cuts at the profile's removal rate for that diameter times `removal_rate_factor` (FabriCAD's rates are several times a real roughing pass).
  - **Corners:** inside corners along the approach that are tighter than the roughing tool's radius get a finishing pass with the largest end mill that fits them. Per corner, the path is a quarter turn at the roughing radius plus lead-in and lead-out, in axial steps of half the tool's diameter, at `finish_feed_mm_min` scaled by diameter ÷ 6. This is what makes a corner radius move the price: on the demo plate, R0.5 → R4 saves 0.7 min per piece.
  - **Holes:** the shop's drill of the hole's size (within 0.05 mm); otherwise the nearest smaller drill, plus opening out (helical) with an end mill.
  - **Not priced** (`quote.not_priced`): a feature no end mill reaches, an opening narrower than the smallest end mill, or a hole no drill or end mill can make. Each is priced with the best tool that fits and listed, like undercuts.
  - **Can't make as drawn** (`quote.problems`: `reach`, `opening`, `hole`, `corner`): the not-priced items above, plus inside corners tighter than the smallest end mill's radius (it leaves its own). The GUI turns each into a HIGH card.
  - Each feature's tools and minutes are in `quote.tooling`.

  The FabriCAD-convention price keeps its own rule (largest tool that fits the feature, from the profile's sizes), so `validate.py` is unchanged.
- **Drilling on the mill** (`drill_on_mill`, D-61): holes share milling's clamps per direction and are billed at the milling machine rate.

With the default profile's placeholder values, test parts quote $60–85 as one-offs in aluminium ($15–21 each for 10), and the six-sided part $164 ($32 each for 10).

## Hosted API

`POST /predict` at `https://gcx-15701--cost-api.us-east.modal.run`, behind the conversion service's API keys (`X-API-Key`; issued with `cadena-cadquery-conversion/keys.py`, revoked the same way). Deploy with `modal deploy cost-model/modal_app.py`.

```
export CADENA_API_KEY=...   # see cadena_client.py SETUP for setting it without shell history
python cost-model/cost_client.py --check
python cost-model/cost_client.py part.step --material steel --threads 10,10 [--model rule|learned|RUN] [--stock LxWxH] [--shop shops/x.yaml]
```

From Python: `from cost_client import predict_cost; predict_cost("part.step", "steel", model="learned")`.

- The server takes STEP only (up to 50 MB). It never runs CadQuery scripts: `cost_client.py` exports them to STEP on the caller's machine.
- `model`: `rule` (default), `learned` (the checkpoint named by `LEARNED_RUN` in `modal_app.py`, now `synth-v5-3k`; `--check` shows it), or any run under `runs/` on the `cost-model-data` volume.
- `shop`: an optional shop profile (YAML or JSON text), checked against `shop_profile/1`; default `shops/fabricad.yaml`.
- `quantity`: optional; adds the shop quote for that many parts (`--quote` on the client).
- The result is `predict.py`'s JSON with USD added, `model.path` cut to the run name.
- Each key's daily limit applies to predictions too, counted separately from conversion jobs (`cost:<key hash>:<day>` in `cadena-api-usage`). A request is counted once the STEP and shop profile have been read.
- One request per container (OCC isn't thread-safe), at most 2 containers, CPU only. About 8–10 s per request when warm.

## Shop profile

Rates, times, tools and removal rates come from a YAML shop profile (`--shop`; default `shops/fabricad.yaml`). It is the validator's `shop_profile/1` format with a `costing` block added. What the cost model requires of it is in [`shop-profile.md`](shop-profile.md#cost-model). `pricing.py` validates it with `cnc_dfm.contracts`, so run `pip install -e "validator[dev]"` from the repo root once, or have `validator/src/` on the path.

## How the estimate works

1. Removed volume = stock − part.
2. **Holes:** find concave cylinders and cones on the part, grouped by axis and split into separate stretches along that axis. A group is a hole if one cylinder wraps more than 60% of the way round and the axis runs through empty space. Each hole's volume is built from its own faces and claimed from the removed volume, so a hole drilled into a pocket floor is separated from the pocket.
3. **Milling features:** the rest of the removed volume, split into connected regions.
4. For each feature, the openings (faces not touching the part) give the approach directions. The primary direction is the largest opening. Clamps per process = distinct primary directions.
5. **Tool size:** the largest standard tool no bigger than the feature width. That is the bore for holes, and the narrowest extent across the approach direction for milling, capped at 40 mm. Cutting time = volume / removal rate for that tool and material.
6. Price each step with the formulas below.
7. **Not priced:** a region is an undercut when more than 2% of its volume (and over 1 mm³) is out of reach of every opening face swept straight into it along its normal (closed T-slots, dovetails, grooves inside a bore). A part looks turned when convex cylinders and cones on one axis make up more than half its surface area and the largest spans the bounding box across that axis. Both are listed in `not_priced` and priced as straight-in milling. A through dovetail is not flagged: it is reachable from its open ends.
8. **Floor:** with no feature recognised (a plain block, a part drawn in metres), the price is one milling setup and clamp with no cutting, €4.92 with the FabriCAD profile, never 0.

It finds holes and pockets with its own rules, separately from the validator's recognisers, so the same recognition runs twice per part and the two can disagree ([`conflicts.md`](conflicts.md) C-13).

## Validation on FabriCAD

`python validate.py [--threads oracle]`. A segment is a run of consecutive milling and drilling steps; geometry before the run counts as stock and geometry after it as the part. Welded samples are reported separately, because CadQuery input is never welded.

| Not welded (preview) | Steps | Features exact | Clamps exact | Clamps ±1 | Median cost error (max) |
| --- | --- | --- | --- | --- | --- |
| Milling | 16 | 15 | 11 | 16 | 0% (14%) |
| Drilling | 25 | 23 | 21 | 24 | 0% (29%) |

Total subtractive cost is −0.3% with true thread sizes and −1.6% with no threads assumed. Welded samples do worse (the worst milling step is 56% off) and are not a target.

Milling clamps are under-counted when FabriCAD gives two features approached from the same side separate clamps. That is the generator's rule (see below), not a geometry miss.

## Training

### Data: graphs and labels

`python dataset.py OUT_DIR [--only id,...]` (about 75 s for the preview on a laptop). It produces one graph per segment, where the input is the part after the segment, as in validation.

- **Graph:**
  - one node per face, with a 10×10 UV grid of point, normal and inside-face mask, plus surface type and log area;
  - one edge per shared B-rep edge, in both directions, with 10 samples of point and tangent.
  - Coordinates are centred and scaled to the part's half-extent. The axes are kept, because approach directions depend on them.
- **Labels from the substeps:** a final face belongs to the latest feature whose removed volume (previous state − substep) it bounds. That gives each face:
  - a feature type (from the description text; 0 = not machined in this segment);
  - an instance id;
  - its feature's primary approach direction.

  Edges get "same feature" labels. Each part gets its true features and clamps per process, its true step costs and thread sizes, and the rule baseline's counts and geometric cutting time.
- **Preview:** 30 samples → 36 graphs, 17–82 faces each. Welded segments are flagged (`welded`). Some of their features have no faces after labelling, so they are excluded from training with `--exclude-welded`.

### Model

`OpsModel`, 0.70M parameters, UV-Net style:
- **Encoder:**
  - a 2D CNN over each face's grid and a 1D CNN over each edge's samples;
  - 4 residual message-passing layers over the face graph (hidden size 128).
- **Heads:**
  - face type (20 classes) and approach direction (7) per face;
  - same-feature per edge;
  - Poisson log-rates of milling/drilling features and clamps per part, conditioned on material and log scale.
- **Loss:** cross-entropy for type and direction (on machined faces) + binary cross-entropy for same-feature (edges between machined faces) + Poisson NLL for counts.
- **Training:** AdamW with a cosine schedule. Augmentation: random rotations and mirrors by 90° (48 symmetries), with directions relabelled to match.

`decode` groups machined faces into features: connected components over edges with p(same) > 0.5, each feature taking its faces' majority type and direction. Clamps per process = distinct directions. The count head is a second, direct route to the counts. Either route is priced with `pricing.step_price`, using cutting time from geometry.

### Running

Local, with `uv pip install --python .venv/bin/python -r cost-model/requirements-train.txt` (uses CUDA, MPS or CPU):

```
python train.py --data data/graphs/preview --out runs/x [--epochs 800] [--overfit] [--exclude-welded] [--seed 0] [--test DIR]
```

Outputs `best.pt`, `last.pt`, `history.json` and `summary.json` in `--out`. Validation is a per-sample split (`--val-frac 0.2`). Each evaluation reports face type and direction accuracy, same-feature F1, exact features and clamps per process, and price error, for `model` (decoded faces), `head` (count head) and `rule` (baseline) on the same graphs. `--test DIR` scores a second set at every evaluation without training on it, as `test_*` in `history.json`: for example FabriCAD's graphs when training on synthetic parts. `--exclude-welded` applies to both sets.

Modal, from the repo root:

```
modal run cost-model/modal_app.py::upload --src cost-model/data/FabriCAD/data/preview --release preview
modal run cost-model/modal_app.py::preprocess --release preview        # CPU, one container per sample
modal run cost-model/modal_app.py::fit --release preview --run NAME --args "--epochs 800 --exclude-welded"
modal volume get cost-model-data runs/NAME cost-model/runs/
```

| Resource | Contents |
| --- | --- |
| App `cost-model` (run on demand, not deployed) | `build_graphs` (CPU, up to 20 containers), `train` (L4, A10G fallback, one container, 4 h timeout) |
| Volume `cost-model-data` | `raw/<release>/` (CSVs and STEP only), `graphs/<release>/`, `runs/<run>/` |

It shares the workspace's $30/month budget with the conversion service. Preview preprocessing takes about 30 s. On the GPU an epoch takes about 0.08 s, so 800 epochs on the preview is a minute or two.

### Results on the preview (not a benchmark)

- **Overfitting all 36 graphs (400 epochs):** face type 94%, direction 94%, same-feature F1 1.00, median price error 1%. The pipeline learns.
- **Held-out, not welded (3 seeds, 3–6 validation samples, 21–24 training graphs, 800 epochs):**
  - face type on machined faces 60–91%, direction 83–93%;
  - exact feature and clamp counts mostly 25–80%;
  - median price error 0–16%.

  The rule baseline does better on the same splits (median price error 0%, worst 8%). With 21–24 training graphs that's expected. The 1k-detailed release (about 1,000 parts) is the first real test.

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
- **DFM effort is not priced.** Corner radius, wall thickness and tool reach don't enter the formula: a feature's tool is the largest that fits its width, and its time is its volume over the removal rate. A DFM fix changes the price only when it changes the clamp or feature count (dollars), or the removed volume (cents).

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

- **Checkpoint args must be plain types.** `predict.py` loads with `weights_only=True`, which rejects a `pathlib.Path`. `train.py` saves every argument that is a path as a string.
- **Booleans run on the calling thread.** CadQuery runs them on OpenCascade's thread pool by default, and on macOS some curved-surface intersections overflow those threads' small stacks (SIGBUS, at random). `approach.py`, imported by the estimator, `dataset.py` and `synth.py`, turns that off.
- **No `from __future__ import annotations` in `modal_app.py`.** It turns the endpoint's type hints into strings, and FastAPI can't resolve `UploadFile`, which is imported inside `web()`. The container crash-looped at startup and requests hung with no error.
- **Don't use `Shape.BoundingBox()`.** CadQuery's box uses the shape's triangulation once it has one, and estimating tessellates the part. A second `predict()` on the same shape got a stock 0.018 mm taller, a 72 mm³ slab from −Z, and an extra milling feature and clamp (+$2). Use `approach.bbox()`, which is exact.
- **MPS has no `scatter_reduce` amax.** Per-part max pooling loops over the graphs in a batch instead.
- **Keep CadQuery out of the training image.** `model.py`, `train.py`, `pricing.py` and `vocab.py` import only torch and numpy. The feature vocabulary lives in `vocab.py`, not `dataset.py`.
- **The undercut check's booleans can fail** (OCC returns a null shape on some welded FabriCAD regions) and once crashed `validate.py`. `_hidden_mm3` returns None then and nothing is flagged; never let it break a price.
- **Welded-sample results depend on run order.** Sample 81 gave 5 milling and 11 drilling features after the rest of the preview in one process, but 4 and 5 when run alone (shapes are cached and tessellated across segments). Compare unwelded numbers only, or run a sample alone.
- **Welded segments can give empty removed volumes,** and `distance()` on an empty shape raises. `dataset.py` skips them; those segments are flagged `welded`.
- **Poisson NLL with `log_input=True` drops the constant term,** so the count loss (and the total) goes negative. That's expected.

- **Holes merge with pockets in the removed volume.** FabriCAD often drills into pocket floors, so whole removed regions can't be classified as hole or pocket. Holes are found from the part's own faces and cut out of the removed volume first.
- **Coaxial holes at both ends of a shaft** formed one group whose midpoint is solid material, so both were rejected. Groups are split into separate stretches along the axis.
- **Build each hole's volume from its own faces.** A single cylinder at the counterbore radius over the full depth takes a bite out of a neighbouring hole. That bite became a phantom hole and the rest was double-counted as milling. Each piece of removed volume is claimed once.

- **FabriCAD's removal rates make small tools look free.** A Ø1 end mill interpolated from the table removes ~30,000 mm³/min, so clearing a corner by volume took 0.02 min. The quote times small-tool work by path length and feed (`_finish_min`), not by volume.
- **Tool exchanges is not a usable target.** It is always 1 for milling and drilling, whatever tools are used. Only in turning does it equal the number of tools.
- **Probe on the exact surface, not on the mesh.** A tessellation point on a curved face sits up to the mesh deflection (0.1 mm) inside the surface, so walls look like openings. `_point_on` projects onto the surface. This bug roughly doubled the number of directions per feature.
- **Face centroids can fall outside the face.** For example, an O-ring groove's annulus has its centroid in the hole. Use a point on a mesh triangle, then project it.
- Box stock is centred on the origin with L×W×H along x, y and z. Cylinder stock (`Abmaße` of 2 values, length × diameter) runs along +z from z = 0. Only the delivery step's volume confirms the stock; there is no stock STEP file.
- `Kosten[($)]` is in EUR. CSVs use `;` separators, the tool column header has a leading space, and `-` means not applicable.
- After welding, the part is a multi-solid compound. Some milling features after a welding step show no openings (`''` in the output). This only happens on welded samples, and the cause hasn't been investigated.
