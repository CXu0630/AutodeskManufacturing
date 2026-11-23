---
name: cnc-dfm-fix-brief
description: Generator-side guide to a CNC DFM generator brief (brief.json) - how to read issues, honor locked critical features and constraints_on_fix, check related_rules margins before changing a parameter, never act on pending_user items, and request re-validation. Use when editing a CadQuery model in response to DFM validation feedback, or when acting as the CAD generator in a validate-fix loop.
---

# Acting on a DFM brief (generator side)

The validator tells you **what** is wrong and **why**, with the rule data. It never tells you how to fix it; that
is your decision. You may change the model; you may not change the validator's inputs, outputs or the ruleset.

Input: `runs/<request_id>/iter-<n>/brief.json` (`schemas/generator_brief.schema.json`) and the model source.

## Read the brief in this order

1. `status`: act only on `changes_required`. `clean` means done; `blocked_on_user` means wait for the user.
2. `constraints.locked_features`: for each critical feature, the `locked` parameters with their current values, its
   `locator`, `function`, `model_parameters` (the names in the model that drive it) and `tolerances`. **Never change a
   locked value**, and never change a `model_parameters` entry in a way that moves a locked value.
3. `constraints.global`: material and machine are fixed; stay in the envelope; any `restore CF-…` line means you broke
   a lock last time: restore that value before anything else.
4. `issues`, most severe first. Per issue:
   - `rule`: the EARS text, strength (`shall` must be fixed; `should` is a cost or best-practice change), rationale.
   - `feature`: where (`locator.point_mm`, direction), measured parameters, and `model_parameters_hint`.
   - `check`: `parameter`, `operator`, `required`, `measured`, `margin` (how far off), `preferred_value` (aim here if
     you can, not just at the limit).
   - `related_rules`: other rules on the same or adjacent features, with **current margins**.
   - `constraints_on_fix`: what this fix must not touch.
5. `advisories`: preferences (larger corner radii, fewer hole sizes). Apply only if free and safe.
6. `pending_user`: **read-only context. Never act on it.** These are the user's decisions (conflicts with locked
   features, missing inputs, items under review). Do not "help" by changing a locked feature or guessing an input.
7. `acceptance`: the next iteration passes when there are no blocking or major issues, no new issues, locked
   parameters are unchanged and every critical feature still binds.

## Before changing a parameter

- Find every issue and related rule that involves it. Check each related margin: if a related rule has margin
  close to zero or `review` status, your change must not move it the wrong way (e.g. widening a pocket to fix its
  corner radius or depth ratio thins the neighbouring wall, whose W-01 margin is in the brief).
- Prefer the smallest change that clears the limit with margin, ideally reaching `preferred_value`.
- Change parameters, not geometry by hand, where the model is parametric; keep the locator points of critical
  features where they are.
- Do not add or remove features the brief does not mention.

## Request re-validation

Write the next ValidationRequest: same `request_id`, `iteration` + 1, `previous_report` set to this iteration's
`report.json`, `model.parameters` updated (or the edited model file). Validate it:
`cnc-dfm check --schema validation_request NEXT.yaml`. Then hand it back for validation. Do not run the validator's
review or report steps yourself, and never edit `runs/`.

## Failure modes

| Situation | Action |
| --- | --- |
| The only way to fix an issue is to change a locked value | Do not; leave it. (If it were truly locked-only, it would already be a conflict for the user.) |
| Two issues pull a parameter in opposite directions | Fix neither by guesswork; state the trade-off when handing back |
| A fix would break a related rule | Choose a different lever or a smaller change; say which related margins you protected |
| `restore` line in global constraints | Restore the locked value first; nothing else counts until it binds unchanged |

## Exit criteria

A new request that validates, changes only what the issues called for, leaves every locked value and critical
feature locator unchanged, and comes with a short note listing the parameters changed and the issues they target.
