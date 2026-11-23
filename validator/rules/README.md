# CNC milling DFM rules: machine-readable ruleset

Ruleset `cnc-milling-dfm` v2.0 (2026-11-20). 93 EARS statements. Same content as `CNC_Milling_DFM_Rule_Matrix_EARS.xlsx`.

## Files

| File | Use |
|---|---|
| `cnc_milling_rules.yaml` | Canonical copy. Readable by agents and people. |
| `cnc_milling_rules.json` | Identical data, for software. |
| `cnc_milling_rules.schema.json` | JSON Schema (draft 2020-12). Both files validate against it. |

## Top level

- `ruleset`: id, version, date, canonical units, enums for `materials` and `machines`.
- `rules`: one object per EARS statement.
- `sources`: full references. `provenance` citations point here by `id`.
- `open_items`: assumptions, source discrepancies, gaps, and changes from v1.

## Rule fields

| Field | Meaning |
|---|---|
| `id` | Statement ID. `.1` / `.2` suffixes split a rule into a limit and a recommendation. |
| `rule_group` | ID without suffix; groups statements of one rule. |
| `feature` | Feature selector the check runs on (vocabulary below). `part` = whole-part check. |
| `ears.pattern` | `ubiquitous`, `optional_feature` (Where), or `unwanted_behaviour` (If-then). |
| `ears.strength` | `shall` = mandatory limit; `should` = recommendation. |
| `ears.subject` | EARS system name: `part`, `drawing`, or `part_model`. |
| `ears.text` | The EARS statement. |
| `applies_to` | `materials` and `machines` lists. Filter on these. `material_detail` narrows further where the source does (e.g. mild steel). |
| `check` | Typed, machine-evaluable form of the rule (kinds below). Lengths in mm. |
| `source_value` | Threshold as written in the source, original units. |
| `evaluation` | What a checker needs: `geometry` (solid only), `geometry_with_inputs` (solid plus `inputs_required`), `annotation` (tolerances / drawing callouts), `material_data`, or `manual`. |
| `inputs_required` | Data the solid does not carry: design intent, tool or stock catalogs, machine models. |
| `rule_type` | `feasibility`, `limit`, `cost`, `best_practice`, `documentation`. |
| `provenance` | `tier` (1 provided docs, 2 DFMXpress/DFMPro, 3 literature, 4 assumption), `assumption` flag, `primary` and `supporting` citations as `{source, locator}`. |

## Check kinds

| Kind | Count | Fields |
|---|---|---|
| `threshold` | 16 | `parameter` `operator` `value` `unit` |
| `ratio` | 13 | `numerator` / `denominator` `operator` `value` (unitless) |
| `enum_value` | 12 | `parameter` must equal `value` |
| `absence` | 9 | `item` must not exist |
| `minimize` | 8 | `parameter`, optional `target`; smaller is better |
| `standard_size` | 7 | `parameter` must appear in `catalog` (catalog is listed in `inputs_required`) |
| `maximize` | 4 | `parameter`: larger is better; no pass/fail |
| `presence` | 4 | `item` must exist |
| `tolerance_table` | 4 | `rows` looked up by `lookup_key`; `null` max = no upper bound |
| `annotation` | 3 | drawing must carry each item in `required` |
| `manual` | 3 | `description` for human or agent review |
| `accessibility` | 3 | at least `min_access_directions` tool access directions; `access_model` says which |
| `comparison` | 2 | `left` `operator` `right` (two measured quantities) |
| `default_tolerance` | 2 | `plus_minus` applied where no tolerance is stated |
| `compound` | 1 | all `checks` must pass |
| `collision` | 1 | no collisions among `bodies` |
| `envelope` | 1 | bounding box `<=` `value` [x, y, z] |

`approx: true` marks a value the source gives as approximate. Operators: `<` `<=` `==` `!=` `>=` `>`.

## Evaluation coverage

| `evaluation` | Statements |
|---|---|
| `geometry` | 54 |
| `geometry_with_inputs` | 24 |
| `annotation` | 11 |
| `manual` | 3 |
| `material_data` | 1 |

## Feature vocabulary

`blind_drilled_hole`, `blind_hole`, `blind_tapped_hole`, `bottom_fillet`, `cavity`, `cavity_for_square_mating_part`, `coated_toleranced_feature`, `cutter_exit_edge`, `deep_cavity`, `drilled_hole`, `end_milled_slot`, `floor_fillet`, `hole`, `hole_intersecting_cavity`, `hole_on_curved_face`, `hole_or_pocket_near_wall`, `hole_seat`, `insert`, `internal_vertical_corner`, `machined_feature`, `machined_surface`, `machined_text`, `milled_face_next_to_unmachined_shoulder`, `milled_feature`, `milled_feature_tolerance`, `narrow_region`, `opposing_pocket_walls`, `outside_edge`, `part`, `partial_hole`, `pocket`, `radius_adjoining_milled_face`, `sharp_outside_edge`, `slot_or_keyway`, `surface_finish_callout`, `tapped_hole`, `thin_flat_part`, `thread`, `thread_or_insert`, `toleranced_dimension`, `undercut`, `unsupported_wall`, `untoleranced_angle`, `untoleranced_orientation_or_form`, `untoleranced_size_or_location`, `wall`

## Input vocabulary

`blank_type`, `bullnose_corner_radii`, `critical_features`, `cutter_diameter`, `fixture_model`, `functional_requirement`, `functional_thread_length`, `keyseat_and_form_cutters`, `machine_kinematics`, `mating_part_geometry`, `operation_type`, `production_volume`, `required_depth`, `seat_required`, `standard_cutters`, `standard_drill_sizes`, `standard_stock_sizes`, `text_font_spec`, `thread_series`, `through_hole_allowed`, `tool_assembly`, `tool_diameter`, `tool_library`, `wear_concern`

## Example: rules for a metal part on a 3-axis machine

```python
import yaml
d = yaml.safe_load(open("cnc_milling_rules.yaml"))
rules = [r for r in d["rules"]
         if "metal" in r["applies_to"]["materials"]
         and "3-axis" in r["applies_to"]["machines"]]
mandatory = [r for r in rules if r["ears"]["strength"] == "shall"]
```

This returns 86 statements, of which 21 are `shall`.

## Conventions

- Parameter names (`corner_radius`, `hole_depth`, ...) are defined by the rule text; they are not bound to a CAD API. A checker maps them to measured quantities.
- Values converted from inches are rounded to 0.001 mm; `source_value` keeps the original.
- Assumption statements: P-07.3, W-02. See `open_items`.
