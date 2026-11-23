# Shop profiles

A shop profile is one JSON file per shop, describing its times, rates, tools and capabilities. Any part of the pipeline that depends on the shop reads it. Each such part, a **consumer**, lists below what it requires. A profile can hold keys for every consumer at once, and each consumer ignores keys it doesn't use.

Profiles live in [`shop-profiles/`](../shop-profiles/) at the repo root. The project-wide default is `shop-profiles/fabricad.json`, with the rates recovered from FabriCAD. To describe a real shop, copy it to `shop-profiles/<shop>.json` and replace the values. The cost model is the only consumer so far.

## Format

- **JSON object.** Keys that belong to one process sit under that process's name (`milling`, `drilling`). Keys for the shop as a whole sit at the top level.
- **Optional keys:** `name` is free text.
- **`units` block (required):** declares the units the profile is written in. Every profile uses the same standard units below. The only free choice is the currency code.

```json
"units": {"currency": "EUR", "time": "min", "cost_rate": "currency/h", "length": "mm", "removal_rate": "mm3/min"}
```

| Kind | Unit |
| --- | --- |
| `currency` | Any currency code; the profile's own choice |
| `time` | minutes (never seconds) |
| `cost_rate` | profile currency per hour |
| `length` | mm (tool diameters, sizes) |
| `removal_rate` | mm³/min |

A property of a new kind adds a new entry to `units`, documented here, rather than changing an existing unit. Each consumer checks the entries it relies on and leaves the rest alone.

## Adding a consumer

- Add a section below listing the keys it requires, with their units and what it uses them for.
- Check those keys and the `units` entries it relies on when it loads a profile. Don't reject keys you don't recognise: they may belong to another consumer.
- Add any new keys to `shop-profiles/fabricad.json` too, or say that the default profile doesn't cover them.

## Cost model

Reads the profile to turn predicted operations into time and price ([`cost-model.md`](cost-model.md)). Loaded with `load_shop(path)` in `cost-model/pricing.py`, or `--shop` on `predict.py`. `train.py` and `validate.py` use the default profile.

**What it affects:**
- **Price:** every number in the formulas below comes from the profile.
- **Cutting time on both routes:** `tools` and `removal_rate` set each feature's cutting time, through the rule estimator's geometry. The trained model uses that time too.
- **Not the trained model's predictions:** the model reads only the part's shape, material and size, and predicts feature and clamp counts. Those counts follow FabriCAD's conventions. A shop that counts clamps differently needs the model fine-tuned on its own jobs, not a different profile.

### What it checks

`load_shop` rejects a profile if:
- `units.currency` is missing, or `time`, `cost_rate`, `length` or `removal_rate` differ from the standard;
- any required key below is missing;
- `personnel_on` is neither `handling` nor `total`.

A part in a material with no `removal_rate` table raises an error naming that table.

### Required keys

**Top level**

| Key | Unit | Used for |
| --- | --- | --- |
| `usd_rate` | USD per 1 unit of currency | The `_usd` output fields. 1.0 for a USD shop. Set by hand: it's not fetched, so update it when the rate moves |
| `setup` | min | Fixed setup time per step (each process is one step) |
| `clamp` | min | Handling time per clamp. The biggest driver of price |

**`milling`**

| Key | Unit | Used for |
| --- | --- | --- |
| `personnel_rate` | currency/h | Labour cost |
| `personnel_on` | `handling` or `total` | `handling`: labour billed on setup and clamping time only. `total`: on the whole step |
| `machine_rate` | currency/h | Machine cost, billed on cutting time |
| `fixed` | min | Fixed cutting time per step |
| `per_feature` | min | Extra cutting time per feature |
| `tools` | mm | Available cutter diameters |
| `max_tool` | mm | Largest cutter used, even if a feature is wider |
| `removal_rate` | mm³/min | `{material: {diameter: rate}}` |

**`drilling`**

| Key | Unit | Used for |
| --- | --- | --- |
| `personnel_rate`, `personnel_on`, `machine_rate`, `fixed`, `tools`, `removal_rate` | as for milling | as for milling |
| `plain_hole` | min | Time per unthreaded hole |
| `thread_per_mm` | min per mm | Time per threaded hole, times its nominal size (M10 → 10) |
| `tool_change` | min | Fixed per drilling step |

**Materials:** `removal_rate` needs an entry for each material you quote, under its canonical name `steel` or `aluminium`. `--material` also accepts `aluminum`, `baustahl` and the FabriCAD names, and maps them to these.
- Diameters are keys written as strings (`"10"`).
- Rates are interpolated linearly between diameters, scaled linearly below the smallest, and held at the largest above it.

### Where each key enters the price

For each process with at least one feature (`pricing.step_price`):

```
cut       = Σ feature cutting time + fixed
            + per_feature · features                                   (milling)
            + thread_per_mm · Σ thread sizes + plain_hole · plain holes   (drilling)
handling  = setup + clamp · clamps
time      = cut + handling + tool_change                                 (tool_change: drilling only)
personnel = personnel_rate / 60 · (handling if personnel_on = "handling" else time)
machine   = machine_rate / 60 · cut
cost      = personnel + machine
```

**Feature cutting time** = removed volume / `removal_rate[material][tool]`. The tool is the largest entry in `tools` no wider than the feature: the bore for a hole, or the narrowest extent across the approach direction for milling, capped at `max_tool`.

**Threads:** thread sizes aren't visible in the geometry, so they come from `--threads`. Holes without a size are priced as plain.

**Output:** costs (`cost`, `breakdown`, `total_cost`) are in the profile currency, with the code in `currency`. The `_usd` fields are those amounts times `usd_rate`.

### Filling it in for a real shop

The values worth getting right first, in order:

1. **`clamp` and `setup`:** handling is about 88% of a milling or drilling step's time in FabriCAD.
2. **`personnel_rate`, `personnel_on` and `machine_rate`:** ask whether the shop bills labour on handling only or on the whole step.
3. **`removal_rate`** per material and tool, and the `tools` the shop actually stocks.
4. **The small times** (`fixed`, `per_feature`, `plain_hole`, `thread_per_mm`, `tool_change`): a few percent of the price.

### FabriCAD's values

| Key | Milling | Drilling |
| --- | --- | --- |
| `personnel_rate` (`personnel_on`) | 35 €/h (handling) | 30 €/h (total) |
| `machine_rate` | 60.78 €/h | 2.90 €/h (some presses 2.11) |
| `fixed` | 0.253 min | 0.1667 min |
| `per_feature` / `plain_hole` | 0.179 min | 0.166667 min (10 s) |
| `thread_per_mm` | – | 0.033333 min (2 s) |
| `tool_change` | – | 0.1667 min |
| `setup`, `clamp` | 5 min, 3 min | 5 min, 3 min |

These were recovered from the preview data: see "How FabriCAD prices a step" in [`cost-model.md`](cost-model.md). `usd_rate` is 1.16, set by hand in 2026-11.

## Pitfalls

- FabriCAD's cost column is headed `Kosten[($)]`, but the values are EUR. The default profile says `EUR`.
- FabriCAD gives some times in seconds (10 s per plain hole, 2 s per mm of thread). Convert to minutes before entering them. The unit check can't catch a number entered in the wrong unit.
- Output fields don't name a currency (`cost`, not `cost_eur`), so a USD or GBP profile isn't mislabelled. Read `currency`.
