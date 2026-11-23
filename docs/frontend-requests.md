# Frontend requests: format conversion and cost prediction

What the GUI needs to integrate the two backend pieces that are built so far:
- **Format conversion:** CAD or mesh → CadQuery ([`cadena-cadquery-conversion.md`](cadena-cadquery-conversion.md)).
- **Cost prediction:** CadQuery → operations and price ([`cost-model.md`](cost-model.md)).

These are requests to the frontend. Nothing here is built in the GUI yet.

## Where the frontend is

`manusense-gui/` on branch `serena`, not yet on `main`. It's a Gradio app with Designer and Machinist views.
- **Input:** CadQuery code only, edited in the app. `backend/geometry.py` runs it in a subprocess and reads the shape from `part` or `result`.
- **Checks:** a stub (`backend/stub.py`) whose rules cover only the two sample parts.
- **Cost:** a placeholder in `stub.analyze()`: `rate_usd_hr × minutes + penalties`, plus `setup_usd × setups / quantity`. It fills `summary.est_cost_usd`, `est_lead_days`, `setups`, `cycle_min` and `tools`. Each fix's `cost_impact_usd` is a hand-set penalty.
- **Shop profile:** a Python dict (`backend/shop.py`) edited in the Machinist view: `axes`, `material`, `min_wall_mm`, `min_drill_mm`, `max_drill_depth_ratio`, `rate_usd_hr`, `setup_usd`, and `tools` as `[id, type, Ø mm, reach mm]`.

## 1. Format conversion: accept CAD and mesh files

Today a designer has to bring CadQuery code. The conversion service turns a file into a CadQuery program.

**Request:** add a file upload to the Designer's Part panel. On upload, send the file to the service, then put the returned program in the code editor and run it as usual.

- **Call it from the server side,** with `cadena-cadquery-conversion/cadena_client.py` (standard library only; `--help` documents its Python API) or the HTTP API:
  1. `POST /jobs` with multipart field `file`;
  2. poll `GET /jobs/{id}` until `status` is `done` or `failed`;
  3. read `result.cadquery_mm_py`.
- **The API key stays on the server.** It comes from the `CADENA_API_KEY` environment variable: never in the browser, the repo or Discord. Ask for a key privately. One key per person, with a daily limit (HTTP 429 when used up).
- **It's slow and asynchronous:** about 30 s with a warm GPU, about 2 min after idle. Show the job's `stage` (normalize, render, rollout, to_cadquery) while it runs, and don't block the UI.
- **Use `?test=true` while building the UI.** It finishes at once with a canned plate result and doesn't count against the limit.
- **Formats:** `.step .stp .iges .igs .stl .obj .ply .off .glb .3mf`, up to 50 MB. Errors: 401 bad key, 413 too large, 415 wrong type.
- **No changes needed to run the result:** converted programs assign `result`, which `geometry.py` already reads.
- **Show the conversion report to the designer** (`result.report`). Converted parts can miss features: in testing, one flange came back with 4 of its 6 bolt holes. A missing hole is a missing operation, so the cost comes out low.
  - Warn when `hausdorff_mm` > 1 mm, or when `steps_converted` < `steps_total`.
  - Keep the original upload, so "Before / after" compares against the real part, not the conversion.

## 2. Cost prediction: replace the placeholder

**Request:** replace the cost part of `stub.analyze()` with `predict()` from `cost-model/predict.py`. The issue checks stay with the analyzer; only the cost moves.

```python
import sys; sys.path.insert(0, "<repo>/cost-model")   # directory name has a hyphen, so not a package
from predict import predict

res = predict(part.shape, material="aluminium", model="rule", shop=None, threads_mm=[], stock=None)
```

Or on the command line, as JSON: `python cost-model/predict.py part.py --material aluminium [--model ...] [--out res.json]`.

- **Pass the shape you already have** (`geo.Part.shape`). The geometry isn't rebuilt, and `face_ids` in the output refer to that shape's `Faces()` order, which `geometry.py` also uses.
- **Material:** `steel` or `aluminium`; `aluminum` also works. Map the shop's material name to one of these, e.g. `Aluminum 6061` → `aluminium`. Other materials aren't priced yet.
- **Model:** `model="rule"` is the default and the one to use for now. It needs no torch, takes about 0.4 s and is validated on FabriCAD. A checkpoint path such as `runs/<run>/best.pt` switches to the trained model (needs torch 2.5.1, about 1.4 s). Make the model a server setting, not something the designer picks. The current checkpoint is trained only on the 30 preview parts.
- **Threads:** sizes aren't in the geometry. If the UI collects them (e.g. "M5 × 4"), pass `threads_mm=[5, 5, 5, 5]`. Otherwise holes are priced as plain, which is slightly low.
- **Stock:** optional `cq.Shape`; the default is the part's bounding box.
- **Run it off the UI thread,** and cache it by code hash as `geometry.py` already does for parts.

**Output → current UI fields**

| UI field | From `predict()` | Notes |
| --- | --- | --- |
| `summary.est_cost_usd` | `total_cost_usd` | Per piece, with setup and clamping included in every piece. Quantity isn't modelled: drop the `setup_usd × setups / quantity` term rather than adding it on top |
| `summary.cycle_min` | `total_time_min` | Whole step time, including setup and clamping. For cutting time alone, sum `steps[].cut_min` |
| `summary.setups` | sum of `steps[].clamps` | Counted per process, as FabriCAD does: milling and drilling clamp separately |
| `summary.tools` | `features[].tool_mm` (rule model) | Diameters, not tool IDs. Learned models don't return tools |
| `summary.est_lead_days` | none | Not predicted. Keep the placeholder, or drop it |
| `suggested_fix.cost_impact_usd` | difference of `total_cost_usd` | Run `predict()` on the fixed code and subtract, instead of a hand-set penalty |
| Cost breakdown (new) | `steps[]` | Per process: `features`, `clamps`, `directions`, `time_min`, `cost_usd`, `breakdown_usd` (personnel / machine) |
| Notes (new) | `assumptions[]` | Show them, e.g. "stock = bounding box", "no threaded holes" |
| Face highlight (new) | `features[].face_ids` (learned models) | Faces of each predicted feature. The rule model gives `centroid` instead |

## 3. Shop profile: one shared file

The cost model reads a JSON profile ([`shop-profile.md`](shop-profile.md); default `shop-profiles/fabricad.json`). The GUI's machinist form edits its own dict with different keys.

**Request:** have the Machinist view load and save a shared profile file, keeping the GUI's own keys alongside the cost model's. Consumers ignore keys they don't use. Then add a section for the GUI's keys, as "Adding a consumer" in `shop-profile.md`.

Overlap with the GUI's current keys:

| GUI key | Cost-model key | Notes |
| --- | --- | --- |
| `rate_usd_hr` | `milling.personnel_rate`, `machine_rate` (and the same for `drilling`) | The cost model splits labour from machine time, per process. Set `units.currency` to `USD` and `usd_rate` to 1.0 for a USD shop |
| `setup_usd` | `setup` (min) | The cost model takes setup time, priced at the labour rate |
| `tools` (end mills, Ø) | `milling.tools` (mm) | The cost model doesn't use reach |
| `material` | key under `removal_rate` | Needs a removal-rate table per material |
| `axes`, `min_wall_mm`, `min_drill_mm`, `max_drill_depth_ratio` | none | For checks, not cost |

The form should also expose `clamp` (minutes per clamp). It drives most of the price, about 88% of a step's time in FabriCAD.

**Needs a decision first:** branch `validator` defines a third shop format, `shop_profile/1` (YAML, `schemas/shop_profile.schema.json`), covering machines, tools, materials and stock. Its schema sets `additionalProperties: false`, so it would reject the cost model's keys. Agree on one file before the GUI writes either.

## 4. Environment

- **CadQuery:** the cost model is tested with `cadquery==2.5.2`, the version pinned in `requirements.txt`. The GUI's `requirements.txt` says `cadquery>=2.4`; pin it to match.
- **Torch:** `torch==2.5.1` (`cost-model/requirements-train.txt`), only if a learned model is configured.
- **Merge:** `manusense-gui` is on `serena` and the cost model on `cxu-sable`. Integration needs both on `main`, or one merged into the other.
