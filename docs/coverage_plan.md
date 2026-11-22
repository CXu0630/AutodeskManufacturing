# Coverage plan

Planned evaluation for every statement in `rules/cnc_milling_rules.yaml` (v2.0, 93 statements). This is the Phase 0 plan; `cnc-dfm coverage` will replace it with `docs/coverage.md`, generated from the evaluator and recognizer registry.

Statuses:
- `implement`: deterministic evaluation, given the listed data. Missing data gives `not_evaluated` with a reason, never `pass`.
- `review-only`: the script gathers evidence and `cnc-dfm-review` decides, or the user does.
- `not_evaluated_by_design`: always `not_evaluated`, with the reason shown in the report.

Needs: `geometry` = the solid; `critical-feature` = `critical_features[]` data; `context` = request `context`; `inputs` = an `inputs_required` value (listed in brackets); `manual` = judgment.

## Totals

| Status | All | `shall` |
| --- | --- | --- |
| implement | 76 | 25 |
| review-only | 11 | 1 (E-02) |
| not_evaluated_by_design | 6 | 1 (A-12) |
| **Total** | **93** | **27** |

`advisory` results (16 `maximize` / `minimize` statements) are inside `implement`.

## Recognizer priority

Ranked by the `shall` statements each recognizer is needed for (`implement` only), then by all statements. A statement that needs two recognizers counts for both.

| # | Recognizer | Produces | `shall` unlocked | All | `shall` statements |
| --- | --- | --- | --- | --- | --- |
| 0 | part summary | bounding box, volume, solid count, face-type survey | 6 | 11 | S-01, TOL-01.1, TOL-01.2, TOL-02.1, TOL-02.2, TOL-03 |
| 1 | hole | `hole` and subtypes (drilled, blind, partial, on curved face), diameter, depth, axis, bottom, entry/exit faces | 7 | 25 | H-03.1, H-05.2, H-06.1, H-06.2, T-01.1, T-02.1, T-03 |
| 2 | wall | `wall`, `unsupported_wall`, `material_to_wall`, gaps between opposing faces | 5 | 8 | H-06.1, H-06.2, P-07.3, W-01.1, W-01.2 |
| 3 | pocket | `pocket` / `cavity` / slot, depth, width, floor, opening direction, opposing walls | 4 | 16 | H-06.1, H-06.2, P-01.1, P-07.3 |
| 4 | access | access directions per allowed setup, undercuts, setup count | 3 | 7 | U-04, A-01, A-11 |
| 5 | internal corner | `internal_vertical_corner`, radius (0 = sharp), owning pocket | 2 | 11 | F-01, F-02.1 |
| 6 | floor fillet | `floor_fillet` / `bottom_fillet`, radius, wall-floor angle | 0 | 4 | — |
| 7 | outside edge | chamfer vs fillet on convex edges | 0 | 2 | — |

The part summary is cheap and comes first regardless of rank. The wall recognizer is the hardest: a thin wall usually comes from two separate cuts (pocket next to a hole, two pockets, a pocket next to the outside face), so it has to be found by measuring between opposing faces, not from any one feature. Threads are not a recognizer: CadQuery solids carry no thread geometry, so thread rules read `critical_features[].thread` and bind it to a recognized hole.

## inputs_required → ValidationRequest

Proposed fields are marked *new*. Shop-specific data lives in a **shop profile** (`schemas/shop_profile.schema.json`, path in `context.shop_profile`): machines, tools, thread series, stock sizes, materials and the shop's override files. Precedence: request field, then shop profile, then nothing (→ `not_evaluated`). Thresholds still change only through override files.

| `inputs_required` | Rules | Request field |
| --- | --- | --- |
| `tool_library` | F-03, F-10, U-02, A-08 | shop profile `tools` |
| `bullnose_corner_radii` | F-10 | shop `tools.bullnose_corner_radii_mm` |
| `standard_cutters` | A-08 | shop `tools.end_mills` (`diameter_mm`, `corner_radius_mm`, `flute_length_mm`, `reach_mm`) and `tools.chamfer_mills` |
| `keyseat_and_form_cutters` | U-02 | shop `tools.keyseat_cutters` (`diameter_mm`, `width_mm`) |
| `standard_drill_sizes` | H-01 | shop `tools.drills_mm` |
| `tool_diameter` | F-07 | `context.inputs.tool_diameter_mm`: `[{locator, value}]` *new*; else the largest shop end mill that fits the feature (D-12) |
| `cutter_diameter` | P-04 | same key as `tool_diameter` |
| `critical_features` | TOL-04 | `critical_features` |
| `functional_requirement` | F-08, A-04, A-05, TOL-06 | `context.inputs.functional_features`: `[{item, locator, reason}]` *new*, where `item` is the rule's `check.item` / parameter |
| `required_depth` | H-09 | `critical_features[].required_depth_mm` *new* |
| `seat_required` | H-12 | `critical_features[].seat_required` *new* |
| `through_hole_allowed` | H-08 | `context.inputs.through_hole_allowed`: `[locator]` *new* |
| `mating_part_geometry` | P-03 | `critical_features[].mating`: `{square_corners: bool}` *new* |
| `functional_thread_length` | T-01.2 | `critical_features[].thread.functional_length_mm` *new* |
| `thread_series` | T-02.1, T-04 | shop `thread_series` |
| `wear_concern` | T-06 | `critical_features[].thread.wear_concern` *new* |
| `operation_type` | TOL-05 | `critical_features[].tolerances[].operation`, enum from the TOL-05 table *new* |
| `text_font_spec` | TX-02 | `context.inputs.text_font_spec` *new* (unused while TX-02 is not evaluated) |
| `machine_kinematics` | A-11, A-12 | `context.machine.kinematics`, else the shop machine named by `context.machine.name` |
| `tool_assembly`, `fixture_model` | A-12 | none (A-12 is not evaluated) |
| `blank_type` | A-09 | `context.blank.type`, else shop `blank_type` (`stock`, `casting`, `forging` or `weldment`) |
| `standard_stock_sizes` | S-03 | shop `stock_sizes_mm` |
| `production_volume` | A-10 | `context.production_volume` *new* |

Context data the ruleset uses without listing it in `inputs_required`:
- `context.material.hardness_hrc` for M-01.2, else the shop material whose `name` equals `material.detail`;
- `context.material.tags` for P-04 and T-06 (`material_detail`), else the shop material's tags (`mild_steel`, `aluminum`, `hardened`);
- machine `setups` and `envelope_mm`: request, else the named shop machine;
- `context.general_form_tolerance_mm` and `general_angle_tolerance_deg` for TOL-02 / TOL-03 *new*;
- `context.finish` (`{type, thickness_um}`) for TOL-07 *new*.

## Interacting parameters (drive `related_rules`)

A change to one parameter moves the margin on every rule in its row. The brief lists each applicable rule from the row on the same or an adjacent feature.

| Change | Rules affected |
| --- | --- |
| Internal corner radius | F-01, F-02.1/.2, F-03, F-04, F-05, F-06, F-07 (tool bound), F-09, P-07.3 (gap ≥ 2R), P-08, A-08 |
| Pocket or cavity width | P-01.1/.2, P-02, P-07.3, H-06, W-01, W-02 (adjacent wall), F-04 via the corner radius that fits |
| Pocket or cavity depth | P-01.1/.2, P-02, F-04, F-07, P-04, P-07.2, W-02 (wall height) |
| Hole diameter | H-01, H-02, H-03.1/.2, H-04, H-06, T-01.1, T-02.1, T-03, W-01 (wall to neighbours) |
| Hole depth | H-03.1/.2, H-08, H-09, T-03, H-11 |
| Hole position | H-05.1/.2, H-06, H-07, H-10.1/.2, W-01 |
| Wall thickness | W-01.1/.2/.3, W-02, H-06, P-07.3, M-02 |
| Wall height | W-02, P-01 (as depth of the neighbouring pocket) |
| Floor fillet radius | F-08, F-09, F-10, F-11 |
| Thread length / size | T-01.1/.2, T-02.1/.2, T-03, T-04, T-05 |
| Face orientation, draft, freeform | A-01, A-02, A-03, A-04, A-05, U-01, U-04, A-11 |
| Overall size | S-01, S-03, TOL-02, TOL-03 |

## Per-statement plan

| ID | Feature | Strength | Check kind | Recognizers | Parameters | Needs | Status | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F-01 | internal_vertical_corner | shall | threshold | corner | corner_radius | geometry | implement | Sharp concave vertical edges count as radius 0 |
| F-02.1 | internal_vertical_corner | shall | threshold | corner | corner_radius | geometry | implement |  |
| F-02.2 | internal_vertical_corner | should | threshold | corner | corner_radius | geometry | implement |  |
| F-03 | internal_vertical_corner | should | ratio | corner | corner_radius, nearest_standard_tool_radius | geometry, inputs (tool_library) | implement | `==` within uncertainty, else review (D-07) |
| F-04 | internal_vertical_corner | should | ratio | corner, pocket | pocket_depth, corner_radius | geometry | implement | Corner must be bound to its pocket |
| F-05 | internal_vertical_corner | should | maximize | corner | corner_radius | geometry | implement | advisory |
| F-06 | part | should | minimize | corner | distinct_corner_radius_count | geometry | implement | advisory; target 1 reported as preferred value |
| F-07 | milled_feature | should | ratio | pocket, corner | feature_depth, tool_diameter | geometry, inputs (tool_diameter) | implement | Tool = input, else the largest shop end mill that fits (D-12) |
| F-08 | floor_fillet | should | absence | floor_fillet | floor_fillet (presence) | geometry, inputs (functional_requirement) | implement | Present and not declared functional → review |
| F-09 | floor_fillet | should | comparison | floor_fillet, corner | floor_fillet_radius, corner_radius | geometry | implement |  |
| F-10 | floor_fillet | should | standard_size | floor_fillet | floor_fillet_radius | geometry, inputs (tool_library, bullnose_corner_radii) | implement | Catalog: shop tools.bullnose_corner_radii_mm |
| F-11 | bottom_fillet | should | threshold | floor_fillet | wall_floor_angle | geometry | implement | `==` within uncertainty (D-07) |
| E-01 | outside_edge | should | enum_value | edge | edge_break_type | geometry | implement | Only edges that are broken (fillet or chamfer present) |
| E-02 | sharp_outside_edge | shall | annotation | edge | sharp_edge_callout | critical-feature | review-only | Which edges must stay sharp is intent; ask the user |
| E-03 | radius_adjoining_milled_face | should | absence | edge | tangent_blend_to_milled_face | geometry, manual | review-only | Every fillet is tangent; whether a tangent blend is *required* is intent |
| E-04 | cutter_exit_edge | should | presence | edge | burr_relief | geometry, manual | review-only | No measurable definition of relief space |
| H-01 | drilled_hole | should | standard_size | hole | hole_diameter | geometry, inputs (standard_drill_sizes) | implement | Catalog: shop tools.drills_mm |
| H-02 | part | should | minimize | hole | distinct_hole_diameter_count | geometry | implement | advisory |
| H-03.1 | hole | shall | ratio | hole | hole_depth, hole_diameter | geometry | implement |  |
| H-03.2 | hole | should | ratio | hole | hole_depth, hole_diameter | geometry | implement | Collapses into H-03.1 when it fails |
| H-04 | hole | should | threshold | hole | hole_diameter | geometry | implement |  |
| H-05.1 | part | should | absence | hole | partial_hole (presence) | geometry | implement |  |
| H-05.2 | partial_hole | shall | ratio | hole | hole_area_inside_material, hole_area | geometry | implement | Angular fraction of the hole wall inside material |
| H-06.1 | hole_or_pocket_near_wall | shall | threshold | wall, hole, pocket | material_to_wall | geometry | implement | Metal only |
| H-06.2 | hole_or_pocket_near_wall | shall | threshold | wall, hole, pocket | material_to_wall | geometry | implement | Plastic only |
| H-07.1 | drilled_hole | should | threshold | hole | axis_to_entry_exit_normal_angle | geometry | implement | `==` within uncertainty (D-07) |
| H-07.2 | hole_on_curved_face | should | enum_value | hole | entry_face_type | geometry | implement |  |
| H-08 | hole | should | enum_value | hole | hole_type | geometry, inputs (through_hole_allowed) | implement | Blind hole with no through_hole_allowed input → not_evaluated |
| H-09 | blind_hole | should | ratio | hole | modeled_depth, required_depth | geometry, critical-feature (required_depth) | implement | required_depth from the critical feature |
| H-10.1 | part | should | absence | hole, pocket | hole_cavity_intersection (presence) | geometry | implement |  |
| H-10.2 | hole_intersecting_cavity | should | enum_value | hole, pocket | hole_axis_outside_cavity | geometry | implement |  |
| H-11 | blind_drilled_hole | should | enum_value | hole | bottom_geometry | geometry | implement | Flat bottom → fail; cone → review (no standard angles in the ruleset) |
| H-12 | hole_seat | should | enum_value | hole | seat_type | geometry, critical-feature (seat_required) | implement | Only holes whose critical feature sets seat_required |
| P-01.1 | cavity | shall | ratio | pocket | cavity_depth, cavity_width | geometry | implement |  |
| P-01.2 | cavity | should | ratio | pocket | cavity_depth, cavity_width | geometry | implement | Collapses into P-01.1 when it fails |
| P-02 | deep_cavity | should | enum_value | pocket | width_profile | geometry | implement | Only cavities deeper than 4 × width |
| P-03 | cavity_for_square_mating_part | should | enum_value | pocket, corner | corner_treatment | geometry, critical-feature (mating_part_geometry) | review-only | Dog-bone recognition is unreliable; review when a critical feature declares a square mating part |
| P-04 | end_milled_slot | should | ratio | pocket | slot_depth, cutter_diameter | geometry, inputs, context (cutter_diameter) | implement | Mild steel only (material tags); cutter as F-07 |
| P-06 | slot_or_keyway | should | enum_value | pocket | end_geometry | geometry | implement | Slot ends are arcs of radius width/2 |
| P-07.1 | pocket | should | maximize | pocket, wall | min_gap_between_features | geometry | implement | advisory |
| P-07.2 | narrow_region | should | minimize | pocket | region_depth | geometry | implement | advisory |
| P-07.3 | opposing_pocket_walls | shall | threshold | pocket, wall | gap | geometry | implement | Assumption tier → review on fail |
| P-08 | part | should | maximize | corner, pocket | min_concave_radius_or_gap | geometry | implement | advisory |
| P-09 | milled_face_next_to_unmachined_shoulder | should | presence | — | cutter_clearance | geometry | not_evaluated_by_design | Needs the blank to tell machined from unmachined faces |
| W-01.1 | wall | shall | threshold | wall | wall_thickness | geometry | implement | Metal only |
| W-01.2 | wall | shall | threshold | wall | wall_thickness | geometry | implement | Plastic only |
| W-01.3 | wall | should | comparison | wall | wall_thickness | geometry | implement | Right side resolves to the applicable W-01 minimum (D-08) |
| W-02 | unsupported_wall | should | ratio | wall | wall_height, wall_thickness | geometry | implement | Assumption tier → review on fail |
| W-03 | part | should | manual | — | — | manual | review-only | manual |
| T-01.1 | tapped_hole | shall | ratio | hole | thread_length, hole_diameter | geometry, critical-feature | implement | Threads come from critical_features[].thread; solids carry none |
| T-01.2 | tapped_hole | should | minimize | hole | thread_length | critical-feature (functional_thread_length) | implement | advisory; functional_length_mm from the thread |
| T-02.1 | tapped_hole | shall | standard_size | hole | thread_size | critical-feature, inputs (thread_series) | implement | Catalog: shop thread_series |
| T-02.2 | tapped_hole | should | maximize | hole | thread_size | critical-feature | implement | advisory |
| T-03 | blind_tapped_hole | shall | ratio | hole | unthreaded_length_beyond_thread, hole_diameter | geometry, critical-feature | implement | Measured hole depth − thread depth |
| T-04 | thread | should | standard_size | hole | thread_designation | critical-feature, inputs (thread_series) | implement |  |
| T-05 | part | should | minimize | hole | distinct_thread_size_count | critical-feature | implement | advisory |
| T-06 | thread | should | enum_value | hole | thread_type | critical-feature, context (wear_concern) | implement | Aluminum or plastic only (material tags) |
| T-07.1 | thread_or_insert | shall | annotation | — | annotation fields | critical-feature | implement | Missing thread / insert fields → user |
| T-07.2 | insert | should | absence | — | insert_body_in_model | geometry | review-only | More than one solid → review |
| TX-01 | machined_text | should | enum_value | — | text_direction | geometry | not_evaluated_by_design | No text recognizer; B-rep text is not reliably distinguishable from pockets |
| TX-02 | machined_text | should | compound | — | font_family_class, font_size | inputs (text_font_spec) | not_evaluated_by_design | Depends on TX-01 detecting text |
| U-01 | part | should | absence | access | undercut (presence) | geometry | implement | Undercut = machined face reachable from no allowed direction |
| U-02 | undercut | should | standard_size | access | undercut_width_or_radius | geometry, inputs (tool_library, keyseat_and_form_cutters) | implement | Catalog: shop tools.keyseat_cutters |
| U-03 | undercut | should | minimize | access | undercut_depth | geometry | implement | advisory |
| U-04 | undercut | shall | accessibility | access | access directions | geometry, context | implement | Same access model as A-01 / A-11 (D-11) |
| A-01 | machined_surface | shall | accessibility | access | access directions per setup | geometry, context | implement | 3-axis only |
| A-02 | part | should | minimize | access | setup_count | geometry, context | implement | advisory; minimum set cover of access directions |
| A-03 | machined_feature | should | enum_value | part | plane_normal_alignment | geometry | implement |  |
| A-04 | part | should | absence | part | non_functional_draft_or_taper (presence) | geometry, inputs (functional_requirement) | implement | Present and not declared functional → review |
| A-05 | part | should | absence | part | non_functional_freeform_surface (presence) | geometry, inputs (functional_requirement) | implement | Present and not declared functional → review |
| A-06 | part | should | minimize | part | shoulder_count_and_height | geometry | implement | advisory |
| A-07 | part | should | presence | part | parallel_clamping_faces | geometry, manual | review-only | "Large" is undefined; agent judges the candidate face pairs |
| A-08 | machined_feature | should | standard_size | corner, pocket, edge | profile_dimensions | geometry, inputs (tool_library, standard_cutters) | implement | Catalog: shop tools.end_mills / chamfer_mills |
| A-09 | part | should | absence | — | milled_face_crossing_parting_line_flash_or_weld | context, manual (blank_type) | review-only | Stock blank → not_applicable; cast / forged / welded → user |
| A-10 | part | should | presence | part | constant_cross_section | geometry, context, manual (production_volume) | review-only | Only when production_volume is given |
| A-11 | machined_feature | shall | accessibility | access | access directions in tilt range | geometry, context (machine_kinematics) | implement | 3+2 / 5-axis; needs machine.kinematics |
| A-12 | machined_feature | shall | collision | — | collision | inputs (tool_assembly, fixture_model, machine_kinematics) | not_evaluated_by_design | Tool, holder and fixture collision is toolpath-level; deferred in system-proposal |
| S-01 | part | shall | envelope | part | bounding_box | geometry | implement |  |
| S-02 | part | should | threshold | — | blank_allowance_per_dimension | geometry | not_evaluated_by_design | Property of the stock, not the solid (R4) |
| S-03 | part | should | standard_size | part | overall_dimensions | geometry, inputs (standard_stock_sizes) | implement | Catalog: shop stock_sizes_mm |
| S-04 | thin_flat_part | should | threshold | — | finishing_stock | geometry | not_evaluated_by_design | Property of the process, not the solid (R4) |
| TOL-01.1 | untoleranced_size_or_location | shall | default_tolerance | part | general_tolerance_mm | context | implement | Request general tolerance tighter than default → user (D-06) |
| TOL-01.2 | untoleranced_size_or_location | shall | default_tolerance | part | general_tolerance_mm | context | implement | As TOL-01.1, plastic |
| TOL-02.1 | untoleranced_orientation_or_form | shall | tolerance_table | part | plus_minus by part length | geometry, context | implement | Stated general form tolerance tighter than table → user; none stated → report the default (D-06) |
| TOL-02.2 | untoleranced_orientation_or_form | shall | tolerance_table | part | plus_minus by part length | geometry, context | implement | As TOL-02.1, plastic |
| TOL-03 | untoleranced_angle | shall | tolerance_table | part | plus_minus by part length (deg) | geometry, context | implement | As TOL-02.1, angles |
| TOL-04 | toleranced_dimension | should | threshold | — | tolerance_plus_minus | critical-feature, context (critical_features) | implement | Exception: tolerance on a bound critical feature (D-09) |
| TOL-05 | milled_feature_tolerance | should | tolerance_table | — | plus_minus by operation and size | critical-feature (operation_type) | implement | operation from the critical-feature tolerance |
| TOL-06 | surface_finish_callout | should | threshold | — | roughness_ra | critical-feature, inputs (functional_requirement) | implement | Finer than 3.175 µm and not declared functional → user |
| TOL-07 | coated_toleranced_feature | shall | annotation | — | annotation fields | critical-feature, context | implement | Only when context.finish is thick; fields on the critical feature |
| M-01.1 | part | should | manual | — | — | manual | review-only | manual |
| M-01.2 | part | shall | threshold | — | hardness | context | implement | material.hardness_hrc, else shop material; missing → not_evaluated (D-05) |
| M-02 | part | should | manual | — | — | manual, critical-feature | review-only | manual; agent reviews tolerances on thin plastic geometry |
