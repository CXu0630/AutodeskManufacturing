# Frontend requests: format conversion and cost prediction

What the GUI needs to integrate the two backend pieces that are built so far:
- **Format conversion:** CAD or mesh → CadQuery ([`cadena-cadquery-conversion.md`](cadena-cadquery-conversion.md)).
- **Cost prediction:** CadQuery → operations and price ([`cost-model.md`](cost-model.md)).

These were requests to the frontend. **Both are now built** (branch `cxu-gui-fixes`): file upload with conversion (`backend/convert.py`) and the shop-quote price tile (`backend/cost.py`); [`manusense-gui/README.md`](../manusense-gui/README.md) describes them. "Where the frontend is" below is the state before. Agreed with the GUI's owner: the validator's and cost model's schemas are the source of truth, and the GUI adapts their output in one adapter in `app/api.py`.

## Where the frontend is

`manusense-gui/` on branch `serena` (278b395), not yet on `main`: a React app (`web/`) on a stateless FastAPI layer (`app/api.py`: `/api/build`, `/api/analyze`, `/api/fix`, `/api/fix_all`, `/api/shop/default`). The browser talks only to `api.py`, which calls `app/backend/`. Integration goes in `api.py` and `app/backend/`, never in the React app. The old Gradio app (`app/app.py`) is kept only as a fallback.
- **Input:** CadQuery code only, edited in the app. `backend/geometry.py` runs it in a subprocess and reads the shape from `part` or `result`.
- **Checks:** a stub (`backend/stub.py`) whose rules cover only the two sample parts.
- **Cost:** a placeholder in `stub.analyze()`: `rate_usd_hr × minutes + penalties`, plus `setup_usd × setups / quantity`. It fills `summary.est_cost_usd`, `est_lead_days`, `setups`, `cycle_min` and `tools`. Each fix's `cost_impact_usd` is a hand-set penalty.
- **Shop profile:** a Python dict (`backend/shop.py`), served by `/api/shop/default`, edited in the Machinist screen and sent back by the browser with every call: `axes`, `material`, `min_wall_mm`, `min_drill_mm`, `max_drill_depth_ratio`, `rate_usd_hr`, `setup_usd`, and `tools` as `[id, type, Ø mm, reach mm]`.

## 1. Format conversion: accept CAD and mesh files

Today a designer has to bring CadQuery code. The conversion service turns a file into a CadQuery program.

**Request:** add a file upload to the Designer's Part & intent screen. On upload, send the file to the service, then put the returned program in the code editor and run it as usual.

- **Call it from `api.py`** (e.g. a new upload endpoint that starts a job, and one the browser polls), with `cadena-cadquery-conversion/cadena_client.py` (standard library only; `--help` documents its Python API) or the HTTP API:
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

**Request:** replace the cost part of `backend/stub.analyze()` (the `rate_usd_hr × minutes` and `setup_usd × setups / quantity` lines), which `api.py` calls for every analyze and fix, with `predict()` from `cost-model/predict.py`. The issue checks stay with the analyzer; only the cost moves.

```python
import sys; sys.path.insert(0, "<repo>/cost-model")   # directory name has a hyphen, so not a package
from predict import predict

res = predict(part.shape, material="aluminium", model="rule", shop=None, threads_mm=[], stock=None)
```

Or on the command line, as JSON: `python cost-model/predict.py part.py --material aluminium [--model ...] [--out res.json]`.

- **Without the cost model's packages:** the hosted API returns the same JSON from a STEP export, behind the same `CADENA_API_KEY` as conversion: `predict_cost(step_path, material, model=...)` from `cost-model/cost_client.py` ([`cost-model.md`](cost-model.md), Hosted API). Local `predict()` is faster and needs no network.
- **Pass the shape you already have** (`geo.Part.shape`). The geometry isn't rebuilt, and `face_ids` in the output refer to that shape's `Faces()` order, which `geometry.py` also uses.
- **Material:** a `materials[].name` from the shop profile, or an alias (`steel`, `aluminium`, `aluminum`) matched by tag. A material needs removal rates in the profile to be priced, and the trained model accepts only steel and aluminium.
- **Model:** `model="rule"` is the default and the one to use for now. It needs no torch, takes about 0.4 s and is validated on FabriCAD. A checkpoint path such as `runs/<run>/best.pt` switches to the trained model (needs torch 2.5.1, about 1.4 s). Make the model a server setting, not something the designer picks. The current checkpoint is `synth-v5-3k` (synthetic parts; [`synthetic-data.md`](synthetic-data.md)); the rule estimator still matches FabriCAD better on counts and price.
- **Threads:** sizes aren't in the geometry. If the UI collects them (e.g. "M5 × 4"), pass `threads_mm=[5, 5, 5, 5]`. Otherwise holes are priced as plain, which is slightly low.
- **Stock:** optional `cq.Shape`; the default is the part's bounding box.
- **Cache it by code,** as `api.py` already does for parts (`lru_cache` on `_part`). `/api/fix_all` re-analyzes up to six times per call.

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
| Not priced (new) | `not_priced[]` | Show next to the price when non-empty (undercut, turned part, floor price): the price is incomplete |
| Quote (new) | `quote` (call with `quantity`) | The price to show a designer as a quote: `quote.per_piece_usd` for the intent's quantity, `per_job_usd` and `per_piece_breakdown_usd` as the breakdown, `quote.excludes` under it. Keep `total_cost_usd` for before/after comparisons |
| Excludes (new) | `excludes[]` | Show under the price ("excludes programming, stock material, …"), so it isn't read as a shop quote |
| Face highlight (new) | `features[].face_ids` (learned models) | Faces of each predicted feature. The rule model gives `centroid` instead |

## 3. Shop profile: one shared file

The validator and the cost model share one YAML format, `shop_profile/1` ([`shop-profile.md`](shop-profile.md); files in `shops/`, default `shops/fabricad.yaml`). The GUI's machinist form edits its own dict with different keys.

**Done in part:** the Machinist screen can pick a shared profile from `shops/` or auto-selection (`/api/shops`, `shop.profile`; see the GUI README). Its *Custom* form still edits the GUI's own dict.

**Request:** serve `shops/<shop>.yaml` from `/api/shop/default` (as JSON) and have the Machinist screen edit that. Because the API is stateless and the browser sends the shop with each call, validate what it sends on the server before using it, with `jsonschema` against the same schema, or by writing it out and loading it with `cnc_dfm.contracts.load_validated(path, "shop_profile")`. The schema rejects unknown keys. Any GUI-only key it really needs goes into the schema, following "Adding a consumer" in `shop-profile.md`. Shop limits such as minimum wall are thresholds, so they belong in the shop's rule override files, not the profile (D-33; [`conflicts.md`](conflicts.md) C-02).

Where the GUI's current keys go:

| GUI key | Shop profile key | Notes |
| --- | --- | --- |
| `name` | `name` | Also add `source` (where the numbers came from); the schema requires it |
| `machine`, `axes` | `machines[]`: `name`, `config` (`3-axis`, `3+2-axis`, `5-axis`) | The validator reads `setups` and `kinematics` here too |
| `tools` rows `[id, type, Ø, reach]` | `tools.end_mills[]`: `diameter_mm`, `reach_mm` | The schema has no tool IDs or free-text types ([`conflicts.md`](conflicts.md) C-02) |
| `material` | `materials[]`: `name`, `class`, `tags` | A list, not one per shop. Pricing a material needs its `costing.removal_rates_mm3_min` entry |
| `rate_usd_hr` | `costing.<process>.personnel_rate_per_h`, `machine_rate_per_h` | The cost model splits labour from machine time, per process. For a USD shop, set `costing.currency: USD` and `usd_rate: 1.0` |
| `setup_usd` | `costing.setup_min` | Setup as minutes, priced at the labour rate |
| `min_wall_mm`, `min_drill_mm`, `max_drill_depth_ratio` | none: rule override files (`rule_overrides`) | Thresholds stay out of the profile (D-33) |

The form should also expose `costing.clamp_min` (minutes per clamp). It drives most of the price, about 88% of a step's time in FabriCAD.

## 4. Environment

- **CadQuery:** the cost model is tested with `cadquery==2.5.2`, the version pinned in `requirements.txt`. The GUI's `manusense-gui/requirements.txt` says `cadquery>=2.4`; pin it to match. The GUI's venv (`manusense-gui/.venv`) also needs the cost model's packages: `jsonschema`, `pyyaml` (via `validator[dev]`).
- **Torch:** `torch==2.5.1` (`cost-model/requirements-train.txt`), only if a learned model is configured.
- **Packages:** `pip install -e "validator[dev]"` from the repo root installs `cnc_dfm` with `jsonschema` and `pyyaml`. The cost model uses it to read shop profiles.
- **Merge:** `manusense-gui` is on `serena`; the cost model and the validator are on `cxu-sable`. Integration needs them on one branch.
- **Inconsistencies** between the GUI and the other components (issue JSON, severities, setups, face references, quantity) are tracked in [`conflicts.md`](conflicts.md).
