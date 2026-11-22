---
name: cnc-dfm-review
description: Agent judgment step of CNC DFM validation - decide review and manual rule results, make at least two independent cross-checks of the script's measurements (bounding box, OCP ray distance, model parameters), justify or reject overrides with evidence, and write review.json with separate phrasing for the user and the generator. Use after the rules are evaluated and before the report, or whenever a DFM result needs a second opinion.
---

# Review: the judgment the script cannot make

Input: `results.json`, `features.json`, the model source and the request. Output:
`runs/<request_id>/iter-<n>/review.json` (`schemas/review.schema.json`), which the report step reads. You may
not edit results, the model or the ruleset; your judgment is recorded only here.

Helper (run from the project root; the path is relative to this skill's folder):

```
python scripts/cross_check.py bbox      --request REQUEST.yaml
python scripts/cross_check.py thickness --request REQUEST.yaml --feature FEATURE_ID [--quantity wall_thickness]
python scripts/cross_check.py depth     --request REQUEST.yaml --feature FEATURE_ID [--quantity hole_depth]
python scripts/cross_check.py params    --request REQUEST.yaml
```

The first three print a ready `cross_checks[]` entry. `params` prints the model's parameter values read from its
source without running it; you compare them yourself.

## 1. Cross-checks first (at least two, by a different method)

The script's numbers are not evidence about themselves. Before judging anything, re-measure at least two quantities
that drive this run's most severe or closest-to-limit results, each by a **different method** than the recognizer:

| Method | Use it for | Independent because |
| --- | --- | --- |
| `bbox` | overall size, envelope (S-01), stock (S-03) | optimal B-rep box, not the probe's bounding box |
| `thickness` (ray casts) | wall thickness (W-01, W-02, H-06) | rays through the material, not plane-gap / face distance |
| `depth` (ray) | hole or pocket depth (H-03, P-01, F-04) | a ray from the entry, not the face extents |
| `params` (model source) | anything the model sets as a parameter | the designer's stated value, not a measurement |

Pick targets in this order: anything a `shall` fail rests on; anything in the margin band; anything with
`confidence: low`. If a cross-check **disagrees** (`agree: false`), the script result on that quantity is untrusted:
every decision that depends on it becomes `needs_user`, and the report must show the disagreement. Never "fix" the
number.

## 2. Decide every `review` result and every manual / review-only rule

For each, write a decision `pass`, `fail` or `needs_user`, a rationale and at least one evidence item:

- **Margin band** (measured within uncertainty of the limit): decide only if a cross-check pins the value clearly on
  one side, by more than its own tolerance. Otherwise `needs_user`, and say what the shop must confirm.
- **Low-confidence geometry**: decide only with independent evidence (a cross-check or the model source showing
  the feature's intent). A rib the script calls "unsupported" is supported if the source shows it joined on three
  sides; say so and cite the code.
- **Review-only and manual rules** (rigidity, machinability, sharp-edge callouts, clamping faces, inserts, blank
  parting lines): judge from the model source and the request. Most need the user: frame a concrete question.
  Choose `pass` only when the evidence is in hand (e.g. the source has one solid, so T-07.2's "modelled insert"
  cannot apply).
- **Assumption-tier rules** (P-07.3, W-02): the rule's own threshold has no published source; prefer `needs_user`
  unless the value is far from the limit.

Never copy the script's verdict as your decision. "The script says pass" is not evidence.

## 3. Overrides: rare, and only with evidence

An override changes a deterministic `pass` or `fail`. It is justified only when independent evidence shows the
script measured the wrong thing, for example:

- a cross-check shows the wall is 1.2 mm where the script measured 0.7 mm between two unrelated faces;
- the "sharp corner" is an EDM'd or ground feature the request declares, so the milling rule's subject is absent.

It is **not** justified by: the designer wanting it, the value being "close enough", or a rule seeming strict (that
is a shop override file, proposed to the user). Record `{rule_id, feature_id, from, to, reason, evidence[]}`. Every
override is shown to the user in the report.

## 4. Phrasing

- **For the user** (`user_question` on `needs_user` decisions, and anything they will read): plain language, the
  rule's intent, the measured value and the limit, and one concrete question. "The wall between the pocket and the
  +Y face is 0.74 mm; the minimum for metal is 0.762 mm. Can your shop hold 0.74 mm here, or should it be
  thickened?"
- **For the generator**: you write nothing for it here. The brief is built from rule data; never put fix strategies,
  dimensions to try or code in `review.json`.

## 5. Write and validate

Write `review.json` with `schema: review/1`, `request_id`, `iteration`, `decisions`, `overrides`, `cross_checks`.
Then `cnc-dfm check --schema review runs/<id>/iter-<n>/review.json`. A decision for a `(rule_id, feature_id)` that
is not a `review` result is ignored by the report; an override whose `from` does not match the current status is
ignored too, so re-read `results.json` if the run changed.

## Failure modes

| Symptom | Action |
| --- | --- |
| Cross-check script errors (ray left the part) | The feature point is not in material; use another method and say why |
| Not enough evidence to decide | `needs_user` with a specific question; never default to pass |
| Two cross-checks agree with each other but not with the script | Treat the script value as wrong; decisions `needs_user`; flag it |
| You find a recognizer error | Note it in the decision rationale; do not edit `features.json` |

## Exit criteria

`review.json` validates; it has at least two cross-checks using two different methods; every `review` result has a
decision with evidence that is not just the script output; every override has evidence; every `needs_user` has a
question a designer can answer.
