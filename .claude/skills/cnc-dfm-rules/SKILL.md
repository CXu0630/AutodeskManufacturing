---
name: cnc-dfm-rules
description: Select, override and read CNC milling DFM rules (EARS ruleset) for a part - material and machine filtering, shop profiles and per-shop threshold overrides, margin bands, advisories, and how to read results.json without ever treating not_evaluated as pass. Use when evaluating a part against the ruleset, explaining why a rule did or did not apply, adding a shop override, or interpreting rule results.
---

# DFM rules: selection, overrides, results

`cnc-dfm evaluate --request REQUEST.yaml` (or `cnc-dfm run`, which probes first) writes `results.json`
(`schemas/rule_results.schema.json`): one result per rule and target. It never calls a model and is deterministic.

## Where rules and thresholds come from

- The ruleset (`rules/cnc_milling_rules.yaml`, 93 EARS statements) is canonical and read-only. Suspected errors go
  to `docs/ruleset_issues.md` and to the user; never edit it, never invent a rule or threshold.
- **Shop profile** (`context.shop_profile`, `schemas/shop_profile.schema.json`): machines, tools, thread series,
  stock sizes, materials with tags and hardness, blank type, and the shop's override files. Precedence for anything
  both give: request field, then shop profile, then nothing (dependent rules become `not_evaluated`).
- **Overrides** (`override/1` files): the only place a threshold changes. They may change a check's `value`,
  `plus_minus`, `rows` or `minimum`, never its kind, operator or parameter. Shop overrides apply first, then the
  request's. Every result on an overridden rule carries `override_applied`, and the report shows the original value.
  Add an override only with a stated source (e.g. "Shop A machinist, 2026-11-20"); never to make a part pass.

## Selection

1. `applies_to.materials` and `machines` filter by the request's material class and machine config.
2. `applies_to.material_detail` ("mild steel", "aluminum or plastic") is matched against **material tags**
   (`mild_steel`, `aluminum`, class `plastic`). No tags → `not_evaluated` with a missing input, never a guess.
3. Each rule runs on every feature whose `selectors` include its `feature`, once on the part for part rules, or on
   critical-feature data for drawing and tolerance rules (CadQuery solids carry no annotations or threads).
4. "Where …" conditions that need intent (through allowed, seat required, thread wear, blank type, production volume)
   come from the request; when absent, the result is `not_evaluated` with `missing_inputs` naming the field.

## Reading a result

| Status | Meaning | Never |
| --- | --- | --- |
| `pass` | Measured value meets the rule outside the margin band | — |
| `fail` | Measured value violates the rule outside the band | — |
| `review` | Inside the margin band, low-confidence geometry, a manual or review-only rule | call it pass or fail without review |
| `advisory` | `maximize` / `minimize`: a preference, no pass/fail | report it as a defect |
| `not_evaluated` | Missing input, no recognizer, failed binding, or by design; `reason` says which | **treat as pass** |
| `not_applicable` | Feature absent (its recognizer ran) or filtered out | list it except in counts |

Key fields: `measured`, `required` (operator and limit), `margin` (signed; negative = violation), `uncertainty`
(the band half-width), `missing_inputs` (request or shop-profile paths to fill), `confidence`.

**Margin band:** `|measured − limit| ≤ uncertainty (+ 5 % of the limit where the rule is approximate)` → `review`.
Analytic geometry has zero uncertainty, so a value exactly at a `>=` limit passes and at a `>` limit fails.
`==` rules (e.g. F-11 "90°") pass within the band and fail outside it; they are all `should`, so a fail is
minor. F-03 is read as a minimum: corner radius at least 1.3 × the radius of the tool the shop would plan for that
corner (the largest stocked end mill that reaches the depth and leaves that clearance), not the nearest radius.

## Group statements

Some rules are split into a limit and a preference (`.1` / `.2`), but the suffix does not reliably mean
`shall` / `should` (H-05.2 is the `shall`). When a `shall` statement fails, the `should` statements in the same group
that check the same parameter on the same feature are folded into it as `preferred_value`.

## Failure modes

| Symptom | Action |
| --- | --- |
| Many `not_evaluated` with `missing_inputs` | List the inputs once each for the user; do not fill them with defaults |
| A rule you expected is missing | Check `applies_to` and tags; then whether its feature kind is in `recognized_selectors` |
| A result contradicts the geometry you see | Do not edit results; record a review override with evidence (review skill) |
| A threshold seems wrong for the shop | Propose an override file with its source to the user; do not apply it yourself |

## Exit criteria

You can say, for each failing or review result, which rule, which feature, measured vs required, and why the rule
applied; and for each `not_evaluated`, what would let it be evaluated.
