# Ruleset issues

Suspected errors and inconsistencies in `rules/cnc_milling_rules.*` (v2.0, 2026-11-20) and `references/`. The validator never edits the ruleset; each item here gets a provisional handling in [`decisions.md`](decisions.md) and needs an owner's answer.

Checked 2026-11-22. The YAML and JSON validate against the schema and hold identical data; the README's vocabularies and its counts by check kind and evaluation match the data.

## Ruleset

| # | Rules | Issue | Provisional handling |
| --- | --- | --- | --- |
| R1 | H-05, H-06, H-07, H-10, P-07, W-01, TOL-01, TOL-02, M-01 | The `.1` = `shall` limit / `.2` = `should` preference convention (README and `docs/validator.md`) holds in only 8 of 17 multi-statement groups. H-05.1 is `should` and H-05.2 is `shall`. H-06, TOL-01 and TOL-02 split by material, not by strength. P-07 and W-01 have a `.3`. H-07 and H-10 are two `should` statements. M-01 is `should` then `shall`. | Group collapse is keyed on strength, feature and parameter, not on the suffix (D-03) |
| R2 | W-01.3 | `check.right` is the string `"W-01 minimum for material"`, a rule reference rather than a parameter. | Resolve it to the value of whichever of W-01.1 / W-01.2 applies after filtering (D-08) |
| R3 | F-03 (read as `>=`, D-60), F-11, H-07.1, S-02, S-04 | `==` on continuous quantities (ratio 1.3, 90°, 0°, 3.175 mm, 0.4 mm). A real part never meets these exactly, and S-02 / S-04 carry `approx: true` with no tolerance. | Equal within measurement uncertainty; otherwise `review`, never `fail` (D-07) |
| R4 | S-02, S-04 | `blank_allowance_per_dimension` and `finishing_stock` describe the stock and the process, not the finished solid, but both are marked `evaluation: geometry` with no `inputs_required`. | `not_evaluated_by_design` |
| R5 | M-01.2 | `evaluation: material_data` with empty `inputs_required`. Hardness is not on the solid and not among the README's inputs. `applies_to.materials: [metal]` with "hardened metal" only in the text, not in `material_detail`. | Read `context.material.hardness_hrc`; missing → `not_evaluated` (D-05) |
| R6 | TOL-01.1/.2, TOL-02.1/.2, TOL-03 | `ears.subject: part` but `evaluation: annotation`. They state a default the shop meets, not something checkable on the solid; `docs/validator.md` routes only `subject: drawing` to the user. | Route by `evaluation: annotation` as well as `subject: drawing` (D-06) |
| R7 | TOL-04 | `check.exception` is free text (`"critical features"`) rather than a selector. | Exception = the toleranced dimension belongs to a bound critical feature (D-09) |
| R8 | P-04, T-06 | `material_detail` ("mild steel", "aluminum or plastic") is free text. The material enum is only `metal` / `plastic`. | Match against `context.material.detail` by keyword; no match or no detail → `not_evaluated` (D-10) |
| R9 | H-06.2, W-01.2, TOL-01.2, TOL-02.2 | The text says "plastic or composite"; `composite` is not in the material enum. | Composites are requested as `plastic` (D-10) |
| R10 | T-01.1 | `shall` with `rule_type: cost`, so triage gives it `major` rather than `blocking`. Consistent with the source ("limit for metals"), but unusual. | None; flagged only |
| R11 | U-04 | `accessibility` with no `access_model`, unlike A-01 and A-11. | Use the same model as A-01 (any allowed setup direction) on 3-axis and A-11 on multi-axis (D-11) |
| R12 | P-07.3, W-02 | The only assumption-tier statements. P-07.3 is a `shall` feasibility rule, so under the default assumption policy a fail is `review`, not `blocking`. | Per `docs/validator.md` triage |
| R13 | `sources[xometry-2025]` | The reference names `2025_CNC_Machining_Design_Guide_pdf.pdf`; the file is `references/2025_CNC Machining_Design_Guide_pdf.pdf` (a space, not an underscore). | None; flagged only |

## `references/CNC_Milling_DFM_Rule_Matrix.xlsx` vs the YAML

`rules/README.md` says the YAML matches `CNC_Milling_DFM_Rule_Matrix_EARS.xlsx`, which is not in the repo. The repo's workbook is the **v1** matrix: 81 rule IDs, no `.1`/`.2` split.

- **ID differences** are all explained by the ruleset's `change_from_v1` open items. Only in v1: `M-03`, `MA-01`, `MA-02`, `MA-03`, `P-05`, `TOL-08`, `W-04`. Only in the YAML: `A-11`, `A-12`.
- **Same ID, different rule** (hazard when reading the two side by side):
  - `W-02`: v1 means "don't design to the minimum"; v2 means the height/thickness ratio (v1 `W-03`).
  - `W-03`: v1 is the height/thickness ratio; v2 is rigidity.
  - `TOL-05`, `TOL-06`: the TOL rules after TOL-04 are renumbered.
  - `M-02`: v1 is the cost-by-material rule; v2 is plastic tolerances (v1 `M-03`).
- **Thresholds:** no differences beyond rounding. H-06 and W-01 plastic values sit in v1's separate "Plastics" columns; S-02 is 3.2 mm (v1, rounded) vs 3.175 mm (v2).

Use the YAML for every ID and value; the workbook is for reading only.
