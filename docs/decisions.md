# Validator decisions

Append-only log of non-obvious choices for the validator ([`validator.md`](validator.md)). **Open** means provisional, awaiting the owner's answer; the provisional choice is what gets built. Ruleset problems behind some of these are in [`ruleset_issues.md`](ruleset_issues.md) (R-numbers).

## Ruleset interpretation

| # | Status | Decision | Why |
| --- | --- | --- | --- |
| D-01 | Settled | `evaluation: material_data` is valid: the schema enum, the README and the data (M-01.2 only) agree. The `threshold` evaluator handles it, reading `context.material`. | The spec's "known discrepancy" did not hold once checked. |
| D-02 | Settled | The YAML is loaded and schema-validated; a test checks the JSON copy holds the same data. The loader never reads the JSON. | One canonical copy. |
| D-03 | Open | Group collapse is keyed on strength, not suffix. A failing `shall` statement absorbs every `should` statement in the same `rule_group` that checks the **same parameter on the same feature**; the `should` value becomes `preferred_value`. Groups with no `shall`, or split by material, never collapse. | R1: the `.1` / `.2` convention holds in only 8 of 17 groups. |
| D-04 | Settled | `maximize` / `minimize` always give `advisory`, even with a `target` (F-06, A-02). The target is reported as `preferred_value`. | `docs/validator.md`: these have no pass/fail. |
| D-05 | Open | M-01.2 reads `context.material.hardness_hrc`. If it is missing, the result is `not_evaluated` with `missing_inputs`, for every metal part. | R5. The alternative (skip unless `detail` says "hardened") guesses from free text. |
| D-06 | Open | Statements with `evaluation: annotation` route to the user only, like `ears.subject: drawing` (R6). TOL-01: fail if `general_tolerance_mm` is tighter than the default. TOL-02 / TOL-03: fail if a stated general form or angle tolerance is tighter than the length-based table. With none stated, the result is `pass`, with the default that applies as the reason. | These state what the shop delivers when nothing is specified. That is a determination, not an unknown. |
| D-07 | Open | `==` on a continuous quantity passes within the measurement uncertainty (plus the approx band, D-18). Otherwise the result is `review`, never `fail` (F-03, F-11, H-07.1). | R3. Exact equality would fail nearly every real part. |
| D-08 | Settled | W-01.3's `right` (`"W-01 minimum for material"`) resolves to the value of whichever of W-01.1 / W-01.2 survives material filtering, after overrides. | R2. |
| D-09 | Open | TOL-04's exception "critical features" means the tolerance belongs to a bound critical feature. Tolerances in `critical_features[]` are therefore exempt. `general_tolerance_mm` below 0.127 mm fails. | R7. Critical features are the only per-dimension tolerances the request carries. |
| D-10 | Open | `material_detail` is matched by keyword against `context.material.detail` ("mild steel": `mild`, `1018`, `1020`, `A36`; "aluminum": `aluminum`, `aluminium`, `6061`, `7075`, `2024`, `5052`). With no detail or no match, the rule is `not_evaluated`. Composites are requested as `plastic`. | R8, R9. The keyword lists are evaluation data, not thresholds. |
| D-11 | Open | U-04 uses A-01's access model on 3-axis machines and A-11's on 3+2 / 5-axis. | R11. |
| D-12 | Open | F-07 / P-04 without a tool diameter input: per the F-07 note, the tool diameter is at most 2 × the smallest concave radius in the feature. That gives a **lower bound** on depth / diameter. Fail if the bound already exceeds the limit; otherwise `not_evaluated` with `missing_inputs: [tool_diameter]`. | Uses only what the rule note states; never passes on a guess. |
| D-18 | Open | The spec's margin band is `|measured − limit| ≤ uncertainty + rule tolerance`. Rule tolerance is 0, except where `check.approx: true`, where it is `options.approx_tolerance_rel` × |limit| (default 0.05). | The ruleset gives no tolerance for approximate values (S-02, S-04, M-01.2). This is an evaluation setting, not a threshold, but it moves results, so it is exposed and logged. |
| D-26 | Open | Omitted `machine.setups` on 3-axis means each of the six principal directions is a candidate setup; A-02 counts how many are needed. On 3+2 / 5-axis, directions are sampled inside `machine.kinematics.tilt_deg`; with no kinematics, A-11 is `not_evaluated`. | The spec says "derive from config" without saying how. |
| D-32 | Open | With no `context.blank`, every face is treated as machined from stock (A-01, U-01, A-03). | The ruleset has no way to tell stock faces from machined faces without a blank (also why P-09 is `not_evaluated_by_design`). |

## Contracts (deviations from `docs/validator.md`)

| # | Status | Decision | Why |
| --- | --- | --- | --- |
| D-13 | Settled | A feature has `type` (one ruleset `feature` value) and `selectors` (every ruleset `feature` value it answers to: a blind tapped hole is `hole`, `drilled_hole`, `blind_hole`, `tapped_hole`, …). A rule applies to a feature when `rule.feature ∈ selectors`; `part` rules apply once per part. | The ruleset's feature vocabulary is overlapping (46 terms, many subtypes), so one `type` can't select rules. |
| D-14 | Settled | `locked`, `tolerances[].parameter` and feature `parameters` use the ruleset parameter vocabulary (59 names) plus `position`. The spec's example `locked: [diameter, depth, position]` becomes `[hole_diameter, hole_depth, position]`. | `docs/validator.md` says never invent synonyms; the schema enforces it. |
| D-15 | Settled | `features.json`, `results.json`, `review.json` and the rest are wrapper objects with `schema`, `request_id` and `iteration`. RuleResult adds `unit` and `override_applied`. `margin` is signed: negative = violation. | Self-describing files; overrides must be visible per result. |
| D-16 | Settled | Review: `needs_user` requires a `user_question`; overrides may only start from a deterministic `pass` or `fail`, and need at least one evidence item; at least 2 `cross_checks`. | Spec invariants 6 and the review rules, enforced by schema. |
| D-17 | Settled | ValidationRequest adds `options` (`max_iterations` 3, `assumption_policy` `review`, `fingerprint_grid_mm` 1.0, `binding_tolerance_mm` 0.5, `approx_tolerance_rel` 0.05, `timeout_s` 120), `model.conversion_report`, `model_notes`, and the context fields in the coverage plan (`material.hardness_hrc`, `machine.kinematics`, `general_form_tolerance_mm`, `general_angle_tolerance_deg`, `finish`, `blank`, `production_volume`). `context.inputs` is a closed set of keys. | Every `inputs_required` entry needs a home (coverage plan); the spec names config values without a place to put them. |
| D-19 | Settled | Override files change only `value`, `plus_minus`, `rows` or `minimum` of a statement's `check`, never `kind`, `operator` or `parameter`. Each override is recorded on the result (`override_applied`) and in the issue's `rule.provenance.override`, with the original value. | "The only place thresholds change", and every change must be traceable. |
| D-20 | Settled | New contract `schemas/tool_library.schema.json`: `end_mills`, `bullnose_corner_radii_mm`, `drills_mm`, `chamfer_mills`, `keyseat_cutters`. | Five `inputs_required` entries are catalogs inside the tool library. |
| D-21 | Settled | `report.json` carries `user_items[]` (kinds: `conflict`, `missing_input`, `binding`, `review`, `assumption`, `drawing`, `model_note`, `manual`, `unrecognized`), per-critical-feature status, the agent's overrides, cross-checks, a `coverage` block and the embedded `diff`. | What report.md needs, in the order the spec lists. |
| D-22 | Settled | Brief: `clean` means no issues. Conflicts appear only as `pending_user.summary` lines, never as issues. | The generator must never act on them. |
| D-27 | Settled | `feature_id` = `<type>-<first 8 hex of sha256(type + geometry rounded to 0.001 mm)>`. | Stable for identical geometry (spec). |
| D-28 | Settled | Issue fingerprint: `<rule_id>@<cf_id>` when bound to a critical feature, else `<rule_id>@<type>@<x>,<y>,<z>` with the location snapped to `fingerprint_grid_mm`. | Spec's definition, made concrete. |
| D-29 | Settled | Critical-feature escalation is one level per the triage table: `minor` → `major` → `blocking`. | Spec. |
| D-30 | Open | For converted models, if `model.conversion_report` has `hausdorff_mm` > 1 or dropped steps, the report raises a `model_note` user item saying features may be missing. Missing features are never DFM findings. | `docs/cadena-cadquery-conversion.md` Pitfalls: IoU hides missing holes. |

## Tooling

| # | Status | Decision | Why |
| --- | --- | --- | --- |
| D-23 | Settled | `cadquery==2.5.2`, `jsonschema` and `pyyaml` are runtime dependencies; `[dev]` adds `pytest` and `ruff`. Python 3.11–3.12. | The prompt put jsonschema and pyyaml in `[dev]`, but the CLI needs them at run time. CadQuery matches `requirements.txt` and the conversion service. |
| D-24 | Settled | Ruff excludes `cadena-cadquery-conversion/`, `rules/` and `references/`. | Separate service with its own conventions. Pitfall: `ruff format .` also reformats Python code blocks inside Markdown, and it silently rewrote the example in the read-only `rules/README.md`. |
| D-31 | Open | Once approved, `docs/validator.md` is updated where the contracts diverge: the `.1`/`.2` description (D-03), the critical-feature example (D-14), `selectors` (D-13) and the request additions (D-17). | The spec says the schemas win once they exist; edit after Checkpoint 1 approval rather than before. |
