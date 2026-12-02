# Conflicts between components

Places where the components disagree on a format, a name, a definition or a dependency. Resolve each one here: update its status, and record the fix in the docs it touches.

**Components:**
- **conversion:** `cadena-cadquery-conversion/`, on `main`.
- **validator:** `validator/` (code, schemas, ruleset, tests); branch `validator`, merged into `cxu-sable` and moved into its own folder (D-58).
- **cost model:** `cost-model/`, branch `cxu-sable`.
- **GUI:** `manusense-gui/`, branch `serena`, not merged.

Status is **Resolved**, **Open**, **Accepted** (kept on purpose, a known limitation), or **Needs decision** (an owner has to choose).

## Shop profile

| # | Status | Conflict | Now |
| --- | --- | --- | --- |
| C-01 | Resolved | **Three profile formats.** The validator has `shop_profile/1` (YAML, schema). The cost model had its own JSON with a `units` block. The GUI has a Python dict. | The cost model now uses `shop_profile/1`. Its keys were added to the schema as an optional `costing` block, and it reuses `tools` and `materials`. The default is `shops/fabricad.yaml`. The GUI is still separate (C-02) |
| C-02 | Open | **The GUI's shop dict** (`backend/shop.py`) has keys found in neither the schema nor the cost model: `machine`, `axes`, `material` (one per shop), `min_wall_mm`, `min_drill_mm`, `max_drill_depth_ratio`, `rate_usd_hr`, `setup_usd`, and `tools` as `[id, type, Ø, reach]` rows. Limits like `min_wall_mm` are thresholds, which D-33 keeps out of profiles (they belong in override files) | The GUI can now check against a shared profile (`shops/*.yaml`, one of its machines) or an auto-selected one (`shops/presets/auto_select.py`, generic or one shop's presets), chosen on the Machinist screen (`shop.profile`; `manusense-gui/app/backend/checks.py`). Still open: the *Custom* form keeps its own dict (converted on each check; its limits are not used), and editing a shared profile in the GUI. Mapping in [`frontend-requests.md`](frontend-requests.md) §3 |
| C-03 | Resolved | **Units convention.** The validator puts units in key names (`diameter_mm`). The cost model had unsuffixed keys plus a `units` block | Suffixes everywhere (`setup_min`, `machine_rate_per_h`). The `units` block is gone |
| C-04 | Resolved | **Location.** `docs/validator.md` names `shops/*.yaml`, but only `validator/fixtures/examples/shop_profile.shop_a.yaml` existed. The cost model had `shop-profiles/` | `shops/` at the repo root |
| C-05 | Accepted | **Schema strictness.** `additionalProperties: false` means any new consumer must edit `validator/schemas/shop_profile.schema.json`, which the validator owns | Kept: one schema, and a new consumer adds its keys in one optional block, as `costing` did (D-57 in [`decisions.md`](decisions.md)) |
| C-06 | Open | **Hourly rate.** The GUI has one `rate_usd_hr` plus a fixed `setup_usd`. The cost model has labour and machine rates per process, and setup as minutes | Mapping in [`frontend-requests.md`](frontend-requests.md) §3 |
| C-07 | Resolved | **Machines vs. processes.** Validator machines are mills (`3-axis`, `3+2-axis`, `5-axis`). FabriCAD and the cost model price drilling as a separate step on its own machine, with its own clamps. The schema has no drill press, so `shops/fabricad.yaml` lists only a stand-in mill. The machine presets (`shops/presets/machines.yaml`) are mills only for the same reason | Shops are mills only: drilling is an operation on a mill, so `machines[]` stays mills (`3-axis`, `3+2-axis`, `5-axis`) with no drill press or lathe type (D-61). The cost model's shop quote follows this with `costing.quote.drill_on_mill` (on in the shipped profiles): holes share milling's clamps per direction at the milling machine rate. The FabriCAD-convention `total_cost` keeps drilling as its own step ([`cost-model.md`](cost-model.md#shop-quote)) |
| C-27 | Resolved | **F-03's "closest standard tool".** The validator takes the largest shop end mill whose radius is ≤ the corner radius, so stocking a tool just under the corner radius fails F-03 (e.g. R6.5 with Ø12: 6.5 / 6 = 1.08, not 1.3), even when a smaller tool would cut the corner properly. `shops/presets/auto_select.py` plans corners with a tool that leaves 1.3 × clearance (Ø10 for R6.5), so its tool plan and F-03 can disagree on the same corner | F-03 now uses the tool the shop would plan (the largest end mill that reaches the depth and leaves 1.3 × clearance, as `auto_select` plans it) and reads as `>=` 1.3 (D-60) |

## Materials

| # | Status | Conflict | Now |
| --- | --- | --- | --- |
| C-08 | Resolved | **Material identity.** The validator matches materials by profile `name` and `tags`. The cost model used fixed classes (`steel`, `aluminium`). FabriCAD uses German names. The GUI uses free text (`Aluminum 6061`) | The cost model takes a profile material name, or an alias matched by tag (`steel` → `mild_steel`, `aluminium` → `aluminum`) |
| C-09 | Accepted | **Spelling.** Validator tags use `aluminum`; the cost model and FabriCAD say `aluminium`. Both are accepted as aliases, but tags must be `aluminum` | Tags stay `aluminum`. The cost model accepts both spellings as aliases, and the GUI maps any "alumin…" material to the tag (`manusense-gui/app/backend/checks.py`) |
| C-10 | Open | **The trained model knows two materials** (FabriCAD's steel and aluminium). Any other profile material can be priced by the rule estimator, if it has removal rates, but not by the trained model | Needs training data in other materials |

## Geometry and features

| # | Status | Conflict | Now |
| --- | --- | --- | --- |
| C-11 | Accepted | **Direction strings.** The validator and schema use `+X`…`-Z` (upper case). The cost model outputs `+x`…`-z` (`vocab.DIRECTIONS`, `estimate.py`), plus `other` | Each keeps its own case: nothing compares them (the GUI only displays the cost model's directions). Any comparison upper-cases the cost model's first; `other` has no validator equivalent |
| C-12 | Resolved | **Setups vs. clamps.** Validator `machines[].setups` are allowed directions, and its rule A-02 counts the setups a part needs. The cost model's `clamps` are counted per process (milling and drilling separately) by FabriCAD's rule, which can give two features from the same side separate clamps. The GUI shows `summary.setups` | The GUI no longer shows `summary.setups`: it shows the cost model's clamps, labelled "Clamps (milling + drilling)". The validator's setups stay A-02's quantity |
| C-13 | Accepted | **Two hole recognisers.** `validator/src/cnc_dfm/geometry/holes.py` and `pockets.py`, and `estimate.py:_holes` plus the removed-volume split (cost model), find holes and pockets independently, so they can disagree on the same part | Kept separate: they answer different questions (rule checks vs priced operations). Limitation: the same recognition runs twice per part, and each component (GUI, validator, cost model) builds the part itself |
| C-14 | Accepted | **Feature vocabularies.** The validator uses the ruleset's 46 feature terms as `selectors`. The cost model uses FabriCAD's 17 types (`vocab.py`) | Kept separate: the validator's terms are overlapping rule triggers (walls, corners, fillets); FabriCAD's are exclusive, priced operations. They overlap on holes, pockets and slots. Only FabriCAD names steps, shoulders, corner steps, O-ring grooves, fit holes, and counterbores vs countersinks |
| C-15 | Resolved | **Face references.** The GUI's issues carry `face_ids` (indices in `Shape.Faces()` order). The validator locates issues by feature IDs and locators. The cost model's trained route returns `face_ids` in the same order as the GUI | Briefs and locators never carry face indices. The GUI's adapter uses `features.json` `faces` (indices for that run): the validator and the GUI both build the part through a BREP file, so `Faces()` order matches (checked on both samples). Breaks if either stops round-tripping through BREP |
| C-16 | Open | **Threads.** The validator reads threads from `critical_features[].thread` and the profile's `thread_series`. The cost model takes `--threads` (sizes). The GUI collects none | Plan: the validator's `critical_features[].thread` is the one source, and the GUI derives the cost model's `threads_mm` from it. Needs a thread size on the GUI's "Diameter fixed → Fit: Threaded" label, which has none yet |

## Model input

| # | Status | Conflict | Now |
| --- | --- | --- | --- |
| C-17 | Resolved | **Script variable.** The GUI reads `part` or `result`; conversion output assigns `result`; the cost model read only `result` | The cost model reads `result`, then `part` |
| C-18 | Resolved | **The validator needs `model.entrypoint`** in its request, naming the variable or function explicitly. GUI and cost-model scripts have no entrypoint field | `manusense-gui/app/backend/checks.py` passes `part`, else `result`, as `geometry.py` reads them |

## Outputs and the GUI

| # | Status | Conflict | Now |
| --- | --- | --- | --- |
| C-19 | Resolved | **Issue JSON.** The GUI is built for an "issue report" (`check`, `severity` `high`/`medium`, `face_ids`, `suggested_fix.param` / `new_value` / `cost_impact_usd`). The validator writes `report.json` and `brief.json` with severities `blocking`/`major`/`minor`, rule IDs and locators | Adapter in `manusense-gui/app/backend/checks.py` (not `api.py`, which stays unchanged): `blocking` → `high`, `major`/`minor` → `medium`, rule ID as `check`, one card per rule and measurement. The validator's schemas are the source of truth |
| C-20 | Open | **Quantity.** The GUI spreads setup cost over `quantity`. The validator has `production_volume`. The cost model prices one piece with setup included | See [`frontend-requests.md`](frontend-requests.md) §2 |
| C-21 | Open | **Currency.** The GUI is USD-only. The cost model prices in the profile currency and adds USD at a hand-set `usd_rate` | The GUI should read `total_cost_usd` |

## Environment and layout

| # | Status | Conflict | Now |
| --- | --- | --- | --- |
| C-22 | Resolved | **CadQuery pin.** Root `requirements.txt`, `validator/pyproject.toml` and the cost model's Modal images pin `cadquery==2.5.2`. The GUI's `requirements.txt` says `cadquery>=2.4` | `manusense-gui/requirements.txt` pins `cadquery==2.5.2` |
| C-23 | Open | **Packaging.** The validator is an installable package (`pip install -e "validator[dev]"`). The cost model is a script folder (`cost-model/`; the hyphen rules out importing it as a package) that now imports `cnc_dfm.contracts`, falling back to `validator/src/` on the path when the package isn't installed | Works. A `cost_model` package would be cleaner |
| C-24 | Resolved | **Dependencies.** `jsonschema` and `pyyaml` are in `validator/pyproject.toml` but not in root `requirements.txt`. The cost model needs them now | The README setup installs `validator[dev,review]`, which brings `jsonschema` and `pyyaml` |
| C-26 | Resolved | **Validator moved on this branch only.** `cxu-sable` has the validator in `validator/` (D-58); branch `validator` still has it at the root. Commits made there since the merge need merging with rename detection (`git merge` handles plain moves) | `validator` has no commits since the merge; work continues on `pcw-zephyr`, which has the `validator/` layout |
| C-25 | Open | **Branches.** The GUI (`serena`) isn't merged with anything. The validator is merged into `cxu-sable`, but neither is on `main` | `pcw-zephyr` (local) merges `cxu-sable`, `serena-integration`, `victort9-designer` and `gwen/machine-tool-presets`, and wires the validator, designer agent and shop profiles into the GUI. Merge order to `main` still to decide |
