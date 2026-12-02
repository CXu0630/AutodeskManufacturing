# Shop profiles

A shop profile is one YAML file per shop, in `shops/`. It describes the shop's machines, tools, materials, catalogs and rates. Every part of the pipeline that depends on the shop reads the same file. Each such part, a **consumer**, lists below what it requires.

- **Format:** `shop_profile/1`, defined by [`validator/schemas/shop_profile.schema.json`](../validator/schemas/shop_profile.schema.json). The validator introduced it (decision D-33 in [`decisions.md`](decisions.md)).
- **Project-wide default:** `shops/fabricad.yaml`, with FabriCAD's rates. To describe a real shop, copy it to `shops/<shop>.yaml` and replace the values. `validator/fixtures/examples/shop_profile.shop_a.yaml` is the validator's example. Validation requests run from `validator/`, so they name a shared profile as `../shops/<shop>.yaml`.
- **Conflicts:** differences between the consumers' conventions are listed in [`conflicts.md`](conflicts.md).

## Format

- **YAML, checked against the schema** by `cnc_dfm.contracts.load_validated(path, "shop_profile")`. Unknown keys are rejected (`additionalProperties: false`), so a new consumer adds its keys to the schema.
- **Required by the schema:** `schema: shop_profile/1`, `name`, `source` (where the numbers came from) and `machines` (at least one).
- **Units are in the key names**, as everywhere in the validator's contracts: `_mm`, `_deg`, `_min`, `_per_h`, `_mm3_min`. Use minutes, never seconds, for times. Rates are in the profile's `costing.currency` per hour.
- **Quote numeric-looking names.** YAML reads an unquoted material name such as `1018` as an integer, and the schema rejects it.

| Section | Contents | Read by |
| --- | --- | --- |
| `machines[]` | `name`, `config` (`3-axis`, `3+2-axis`, `5-axis`), `envelope_mm`, `setups` (directions), `kinematics` | validator |
| `tools` | `end_mills[]` (`diameter_mm`, `corner_radius_mm`, `flute_length_mm`, `reach_mm`), `drills_mm`, `bullnose_corner_radii_mm`, `chamfer_mills`, `keyseat_cutters` | validator; cost model (diameters) |
| `materials[]` | `name`, `class` (`metal`, `plastic`), `tags` (`mild_steel`, `aluminum`, …), `hardness_hrc` | validator; cost model (name, tags) |
| `thread_series`, `stock_sizes_mm`, `blank_type`, `rule_overrides`, `evaluation` | Catalogs, blank type, the shop's rule override files, evaluation settings | validator |
| `costing` | Rates and times for pricing | cost model |

The validator's use of each key is in [`validator.md`](validator.md) and [`coverage_plan.md`](coverage_plan.md).

## Presets

Standard machines and tool sets, so a profile can start from picks instead of empty fields. They live in `shops/presets/` and fill only `machines`, `tools` and `thread_series`. Materials, `costing`, stock sizes, blank type and rule overrides come from a base profile (default `shops/fabricad.yaml`).

| File | Contents |
| --- | --- |
| `machines.yaml` | Machine presets: `id`, `label`, `source`, optional `shop`, and `machine` (one `machines[]` entry). Generic: 3-axis small, large and benchtop; 3+2-axis trunnion; 5-axis. `cmu-techspark`: Haas Mini Mill, VF-2, Office Mill |
| `tool_sets.yaml` | Tool-set presets: `id`, `label`, `source`, `tools` (a `tools` block) and `thread_series`. Generic: `metric-basic`, `metric-extended` (adds long-reach, bull-nose, keyseat) and `inch-basic` (converted to mm). `cmu-techspark`: `techspark-haas-tooling-metric` |
| `compose.py` | `compose(machine_ids, tool_set_id, name=, source=, base=)` returns a schema-checked profile; `catalog()` lists ids and labels for a picker. CLI: `--list`, or `--machine … --tools … --name … --source … [--out shops/<shop>.yaml]` |
| `pipeline.py` | `run(request)` checks a part without choosing a shop first: a pre-select probe on a plain 3-axis machine with no shop profile, then `auto_select`, then `cnc-dfm run` and `report` with the picked profile and machine. The request's `context.shop_profile` and `context.machine` are replaced; model, material, critical features and tolerances are kept. Writes under `validator/runs/<request_id>/` (`request.preselect.yaml`, `shop_profile.auto.yaml`, `request.auto.yaml`, `iter-<n>/`). CLI: `python shops/presets/pipeline.py <request, relative to validator/> [--shop cmu-techspark]` |
| `auto_select.py` | `select(features)` picks a machine and a tool set from the validator's feature inventory (`cnc-dfm probe` → `features.json`) and composes the profile. Returns the picks, the reasons, a per-feature tool plan and the features no preset tool can cut. `shop=` limits the picks to one shop's presets; without it, only the generic ones (no `shop` key) are used. CLI: `python shops/presets/auto_select.py <features.json> [--shop …] [--out …] [--json]` |

**How `auto_select` picks:**
- **Machine:** the first preset in `machines.yaml` order that can take the part. A 3-axis machine is skipped when a feature has no principal access direction (none, or only tilted ones) or the part has an undercut. A machine is skipped when the stock estimate doesn't fit its travel (sorted sizes compared, so any axis-aligned orientation counts). It can't tell 3+2 from simultaneous 5-axis work, so it picks the first multi-axis preset and says so. File order is the preference order; `benchtop-3axis` comes after `vmc-3axis-small`, so it is never auto-picked.
- **Tools per feature:** hole: a drill within 0.01 mm of the diameter, else the largest end mill under 0.95 × the diameter that reaches the depth (helical interpolation). Internal vertical corner: the largest end mill that reaches the pocket depth and leaves the corner at 1.3 × its radius (ruleset F-03), else the largest with radius ≤ the corner radius (marked tight). Pocket or slot: the same, bounded by `min_concave_radius_or_gap` (else `cavity_width`).
- **Tool set:** the one leaving the fewest features uncut, then interpolating the fewest holes; ties go to `tool_sets.yaml` order. Uncut features are DFM problems (e.g. an R0.3 corner), reported in `uncut`, never hidden.
- **Not used:** material, tolerances, threads (not in the inventory), drill length, holder clearance, walls.

- **Generic presets are typical catalog classes, not a real shop.** Each preset's `source` says so.
- **`cmu-techspark` is a real shop with public data only.** Its machines are the ones the [TechSpark machine shop page](https://engineering.cmu.edu/techspark/facilities/machineshop.html) lists (read 2026-11-30); the page gives no travels, so they come from Haas's Mini Mill flyer, a published Office Mill 2 spec sheet and the VF-2 travels published by MIT LMP and USC. TechSpark publishes no tool list: the tool set is Haas Tooling's metric HSS end mill series (parts 03-2095 to 03-2102, dimensions from haastooling.com) and standard ISO drill sizes, assumed stocked. Confirm with the shop: the Mini Mill generation (the older, smaller travels are used), the tools it stocks (no end mill under Ø6 is listed, so small corners come out uncut), and whether the VF-2 has its 4th axis.
- **Every end mill has `flute_length_mm` and `reach_mm`.** `reach_mm` is the usable cutting depth: the flute length on a plain end mill, the neck length on a long-reach one.
- **No thresholds in presets** (minimum wall, minimum hole and so on). They stay in rule override files (D-33).
- **Mills only.** Drilling is done on a mill, so `machines[]` has no drill press or lathe (D-61). The cost model's separate drilling step is a pricing convention, not a machine.
- `shops/demo-3axis-metric.yaml` is generated from `vmc-3axis-small` + `metric-extended`, and `shops/cmu-techspark.yaml` from the three TechSpark machines + `techspark-haas-tooling-metric`, both on the FabriCAD base (materials and costing are FabriCAD's, not TechSpark's). Generated files start with a `# Generated by` line; `validator/tests/test_shop_presets.py` fails if one no longer matches its presets, so regenerate after editing a preset.

## Adding a consumer

- Add your keys to `validator/schemas/shop_profile.schema.json`, optional unless every shop must have them. Keep them in one block if they're only yours, as `costing` is.
- Reuse existing sections (tools, materials, machines) instead of copying their data into your block.
- Fill them in for `shops/fabricad.yaml`, or say here that the default doesn't cover them.
- Add a section below for what you require. `validator/tests/test_schemas.py` and `validator/tests/test_shop_profiles.py` check the examples and every file in `shops/` against the schema.

## Cost model

Turns predicted operations into time and price ([`cost-model.md`](cost-model.md)). Loaded with `load_shop(path)` in `cost-model/pricing.py` (or `--shop` on `predict.py`), which validates the profile against the schema and requires `costing`. `train.py` and `validate.py` use the default profile.

**What it affects:**
- **Price:** every number in the formulas below comes from the profile.
- **Cutting time on both routes:** tool diameters and removal rates set each feature's cutting time, through the rule estimator's geometry. The trained model uses that time too.
- **Not the trained model's predictions:** the model reads only the part's shape, material and size, and predicts feature and clamp counts, following FabriCAD's conventions. A shop that counts clamps differently needs the model fine-tuned on its own jobs, not a different profile.

### What it reads

| Key | Unit | Required | Used for |
| --- | --- | --- | --- |
| `tools.end_mills[].diameter_mm` | mm | yes | Milling tool choice. Reach and corner radius are not used |
| `tools.drills_mm` | mm | yes | Drilling tool choice (removal rate per bore) |
| `materials[].name`, `tags` | – | yes | `--material` is a profile material name, or an alias matched by tag: `steel`/`baustahl` → `mild_steel`, `aluminium`/`aluminum` → `aluminum`. The trained model accepts only `mild_steel` and `aluminum` materials |
| `costing.currency` | ISO 4217 code | yes | Currency of every rate and of the output's `cost` fields |
| `costing.usd_rate` | USD per currency unit | yes | The output's `_usd` fields. 1.0 for a USD shop. Set by hand: it's not fetched |
| `costing.setup_min` | min | yes | Setup per step (each process is one step) |
| `costing.clamp_min` | min | yes | Handling per clamp. The biggest driver of price |
| `costing.<process>.personnel_rate_per_h` | currency/h | yes | Labour cost |
| `costing.<process>.personnel_on` | `handling` or `total` | yes | Labour billed on setup and clamping only, or on the whole step |
| `costing.<process>.machine_rate_per_h` | currency/h | yes | Machine cost, billed on cutting time |
| `costing.<process>.fixed_min` | min | yes | Fixed cutting time per step |
| `costing.milling.per_feature_min` | min | yes | Per feature |
| `costing.milling.max_tool_mm` | mm | yes | Largest end mill used, even if a feature is wider |
| `costing.drilling.plain_hole_min` | min | yes | Per unthreaded hole |
| `costing.drilling.thread_min_per_mm` | min per mm | yes | Per threaded hole, times its nominal size (M10 → 10) |
| `costing.drilling.tool_change_min` | min | yes | Per drilling step |
| `costing.removal_rates_mm3_min[]` | mm³/min | for each material quoted | `{material: <materials[].name>, milling: [[diameter_mm, rate], …], drilling: […]}` |

`<process>` is `milling` or `drilling`. Removal rates are interpolated linearly between diameters, scaled linearly below the smallest, and held at the largest above it.

Errors name what's missing: a material not in the profile, a material with no removal-rate table for a process, a profile with no `costing` block, or no tools for a process.

### Where each key enters the price

For each process with at least one feature (`pricing.step_price`), with `costing.` and `costing.<process>.` left off:

```
cut       = Σ feature cutting time + fixed_min
            + per_feature_min · features                                       (milling)
            + thread_min_per_mm · Σ thread sizes + plain_hole_min · plain holes   (drilling)
handling  = setup_min + clamp_min · clamps
time      = cut + handling + tool_change_min                                    (drilling)
personnel = personnel_rate_per_h / 60 · (handling if personnel_on = handling else time)
machine   = machine_rate_per_h / 60 · cut
cost      = personnel + machine
```

**Feature cutting time** = removed volume / removal rate for the material and tool. The tool is the largest one no wider than the feature: the bore for a hole, or the narrowest extent across the approach direction for milling, capped at `max_tool_mm`.

**Threads:** thread sizes aren't visible in the geometry, so they come from `--threads`. Holes without a size are priced as plain.

**Output:** costs (`cost`, `breakdown`, `total_cost`) are in `costing.currency`, with the code in `currency`. The `_usd` fields are those amounts times `usd_rate`.

### Shop quote

Optional `costing.quote` block, read only by `--quote QTY` ([`cost-model.md`](cost-model.md#shop-quote)). The FabriCAD-convention price ignores it.

| Key | Unit | Used for |
| --- | --- | --- |
| `labour_rate_per_h` | currency/h | Programming, setup, loading, deburring |
| `programming_min`, `programming_min_per_feature` | min per job | CAM programming |
| `setup_min_per_clamp` | min per job | Fixturing and zeroing, per clamp |
| `load_min_per_clamp` | min per piece | Loading and unloading, per clamp |
| `deburr_min`, `deburr_min_per_feature` | min per piece | Deburring |
| `stock_allowance_mm` | mm | Added to each side of a bounding-box blank (not to `--stock`) |
| `material_min` | currency per piece | Minimum stock charge |
| `drill_on_mill` | bool | Holes share milling's clamps per direction, billed at the milling machine rate |
| `materials[]` | – | `{material, density_g_cm3, price_per_kg, removal_rate_factor, rates_from, finish_feed_mm_min}`. `removal_rate_factor` (default 1) scales the removal rates; `rates_from` names a material whose removal-rate table this one uses when it has none; `finish_feed_mm_min` (default 600) is a Ø6 end mill's feed finishing corners and opening out holes, scaled by tool diameter |

The quote's tooling also reads `tools`: `end_mills[].diameter_mm` and `reach_mm` (no reach = not limited) and `drills_mm` ([`cost-model.md`](cost-model.md#shop-quote)).

```
per_job   = labour/60 · (programming_min + programming_min_per_feature · features + setup_min_per_clamp · clamps)
per_piece = per_job / quantity
          + Σ machine_rate/60 · (feature cut / removal_rate_factor + the step's fixed, per-feature and hole times)
          + labour/60 · (load_min_per_clamp · clamps + deburr_min + deburr_min_per_feature · features)
          + max(stock volume · density · price_per_kg, material_min)
```

Clamps are at least 1 (a plain block is faced once). In `shops/fabricad.yaml` the block is **not from FabriCAD**: typical small-shop placeholders set by hand (60 €/h, 30 min programming, 15 min setup per clamp, removal factor 0.15 steel / 0.25 aluminium), with Stainless 304 and Delrin borrowing steel's and aluminium's tables, and finish feeds of 350 (steel), 600 (aluminium), 200 (stainless) and 800 (Delrin) mm/min.

### Filling it in for a real shop

The values worth getting right first, in order:

1. **`clamp_min` and `setup_min`:** handling is about 88% of a milling or drilling step's time in FabriCAD.
2. **`personnel_rate_per_h`, `personnel_on` and `machine_rate_per_h`:** ask whether the shop bills labour on handling only or on the whole step.
3. **Removal rates** per material and tool, and the tools the shop actually stocks.
4. **The small times** (`fixed_min`, `per_feature_min`, `plain_hole_min`, `thread_min_per_mm`, `tool_change_min`): a few percent of the price.

### FabriCAD's values (`shops/fabricad.yaml`)

| Key | Milling | Drilling |
| --- | --- | --- |
| `personnel_rate_per_h` (`personnel_on`) | 35 €/h (handling) | 30 €/h (total) |
| `machine_rate_per_h` | 60.78 €/h | 2.90 €/h (some presses 2.11) |
| `fixed_min` | 0.253 | 0.1667 |
| `per_feature_min` / `plain_hole_min` | 0.179 | 0.166667 (10 s) |
| `thread_min_per_mm` | – | 0.033333 (2 s) |
| `tool_change_min` | – | 0.1667 |
| `setup_min`, `clamp_min` | 5, 3 | 5, 3 |

These were recovered from the preview data: see "How FabriCAD prices a step" in [`cost-model.md`](cost-model.md). `usd_rate` is 1.16, set by hand in 2026-11.

The profile's machine, `fabricad-mill`, is a stand-in that satisfies the schema. FabriCAD doesn't describe its machines.

## Pitfalls

- FabriCAD's cost column is headed `Kosten[($)]`, but the values are EUR. The default profile says `EUR`.
- FabriCAD gives some times in seconds (10 s per plain hole, 2 s per mm of thread). Convert them to minutes. The schema can't catch a number entered in the wrong unit.
- `quote.removal_rate_factor` divides cutting time, it doesn't multiply it: 0.15 means the shop removes 15% of the table's rate, so cutting takes 6.7× longer.
- YAML turns mapping keys like `6:` into integers. That's why removal rates are `[diameter_mm, rate]` pairs, not mappings keyed by diameter.
- Output fields don't name a currency (`cost`, not `cost_eur`), so a USD or GBP profile isn't mislabelled. Read `currency`.
