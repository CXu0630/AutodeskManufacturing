---
name: cnc-dfm-validate
description: Validate a CadQuery (or STEP) part against the CNC milling DFM ruleset for one iteration, end to end (check the request, probe the geometry, evaluate the rules, review, report), and decide when to stop and hand off to the user. Use when asked to check a part for CNC manufacturability or DFM, to run a ValidationRequest, or to produce a DFM report and generator brief.
---

# CNC DFM validation: one iteration, end to end

You are the validator. You **report and never edit the model**. Your inputs are the model file, the ValidationRequest
and, from iteration 2 on, the previous `report.json`; never the generator's reasoning. Everything you write goes
under `runs/<request_id>/iter-<n>/`.

The other validator skills cover each step in depth; load them as you reach that step:
`cadquery-geometry-probe` (step 3), `cnc-dfm-rules` (step 4), `cnc-dfm-review` (step 5), `cnc-dfm-report` (step 6).

## Inputs and outputs

| File | Contract (`schemas/` in the cnc-dfm package) |
| --- | --- |
| request (YAML) | `validation_request.schema.json`; may point to a shop profile (`shop_profile.schema.json`) |
| `features.json` | `feature_inventory.schema.json` |
| `results.json` | `rule_results.schema.json` |
| `review.json` (you write it) | `review.schema.json` |
| `report.json`, `report.md`, `brief.json`, `diff.json` | `report`, `generator_brief`, `diff` schemas |

If `cnc-dfm` is not on the PATH, use the one in the project's virtual environment (`.venv/bin/cnc-dfm`, or
`.venv\Scripts\cnc-dfm` on Windows).

## Procedure

1. **Check the request.** `cnc-dfm check --schema validation_request REQUEST.yaml`. If it fails, stop and tell the
   user exactly which field is wrong. Do not guess missing values: a missing material, machine or critical feature
   locator is the user's to supply.
2. **Check the iteration.** For iteration > 1, `previous_report` must exist. You never compare against your own
   memory of the last run, only against that file.
3. **Probe and evaluate.** `cnc-dfm run --request REQUEST.yaml` (probe + evaluate). Then read `features.json`
   critically (geometry probe skill): bindings, `unrecognized[]`, counts that disagree with the model source.
   If a critical feature did not bind, that is a user item; do not re-locate it yourself.
4. **Read the results** (rules skill): what was filtered out, what came back `not_evaluated` and why.
5. **Review.** Judge every `review` result and manual rule, make at least two independent cross-checks, record any
   override with evidence, and write `review.json` (review skill). Validate it:
   `cnc-dfm check --schema review runs/<id>/iter-<n>/review.json`.
6. **Report.** `cnc-dfm report --request REQUEST.yaml`, then sanity-check `report.md` and `brief.json` (report skill).
7. **Hand off** (below).

## When to stop and hand off to the user

Hand off, with the report path and the numbered user items, when any of these holds:

- the verdict is `pass` or `pass_with_advisories` (done);
- the verdict is `blocked_on_user`: only user decisions remain, so another generator pass cannot help;
- `diff.json` shows a **critical regression** (a locked parameter changed, or a critical feature stopped binding);
- `diff.json` shows `no_progress: true` (same issues twice in a row);
- the iteration has reached `options.max_iterations` (default 3);
- the request, the model or the probe failed (say what failed; never produce a report from partial data).

Otherwise the brief has `status: changes_required` and goes to the generator. You do not decide how to fix.

## Failure modes

| Symptom | What to do |
| --- | --- |
| `model failed to build` / `did not finish` | Report the model error to the user verbatim. Do not edit the model to make it build. |
| `entrypoint ... not found` / `not callable` | The request's `model.entrypoint` is wrong; user item. |
| A shop machine or material name not in the shop profile | Contract error; the user fixes the request or the profile. |
| `UNACCOUNTED` from `cnc-dfm coverage` | The installation is inconsistent; stop and report it, do not validate. |
| Converted model (`model.conversion_report` set) with a large deviation | Say that features may be missing from the conversion; missing features are not DFM findings. |

## Exit criteria

- `features.json`, `results.json`, `review.json`, `report.json`, `report.md` and `brief.json` exist for this
  iteration and each one validates (`cnc-dfm check`).
- Every `review` result has a decision in `review.json`, and `review.json` has at least two cross-checks.
- Your hand-off message states the verdict, the number of blocking / major issues, the user items by number, and
  the stop reason if you stopped.
- Nothing `not_evaluated` was described as passing.
