---
name: cnc-dfm-report
description: Produce and sanity-check the CNC DFM outputs - report.md and report.json for the user, brief.json for the CAD generator, and diff.json across iterations - and summarise the verdict. Use after the review step, when asked for a DFM report or generator brief, or to explain what changed between validation iterations.
---

# Report and brief

`cnc-dfm report --request REQUEST.yaml` reads `features.json`, `results.json`, `review.json` (if present) and, from
iteration 2, `previous_report`, and writes in `runs/<request_id>/iter-<n>/`:

| File | Reader | Contract |
| --- | --- | --- |
| `report.md` | the user | verdict first, issues, critical features, decisions, overrides, assumptions, not-checked, changes |
| `report.json` | tools, the next iteration | `schemas/report.schema.json` |
| `brief.json` | the generator | `schemas/generator_brief.schema.json` |
| `diff.json` | both (iteration ≥ 2) | `schemas/diff.schema.json`; also embedded in `report.json` |

`cnc-dfm diff --previous P/report.json --current C/report.json` recomputes a diff on its own.

## Sanity checks (do all of them before handing off)

1. **Verdict matches content.** `changes_required` needs at least one issue or a critical regression;
   `blocked_on_user` needs no issues and at least one user item; `pass` needs neither.
2. **Every issue traces** to a rule id and its `source_value`, and its feature has a locator (point and direction),
   never face indices.
3. **Conflicts are not generator work.** No issue may fail on a parameter that its critical feature locks. Conflicts
   appear only in `pending_user.summary` (prefixed `Conflict:`).
4. **Locked features** in the brief carry their current measured values; every bound critical feature is listed.
5. **No fix strategies** anywhere in the brief: required values, preferred values, rule rationale, related-rule
   margins and constraints only. If you see "increase", "move", "change to" or code, the brief is wrong.
6. **Related rules** are present for issues on features that have neighbours, with current margins. A related rule
   with a small or negative margin is the generator's warning that a change may break it.
7. **Not checked is honest.** Every `not_evaluated` is listed by reason; coverage gaps are named; nothing unknown is
   called a pass.
8. **Iteration ≥ 2:** read `diff.json`. Resolved, persisting and new counts must make sense against what the
   generator was asked to change. Any `critical_regressions` entry is blocking and must be at the top of your
   hand-off. Ambiguities (two candidates for one old issue) are listed, not guessed.
9. **Agent overrides** from `review.json` are listed in the report, each with its reason.

If a check fails, the fix is upstream (request, review or a bug in the tools), never a hand edit of the outputs.

## Summarising for the user

Lead with the verdict and the counts, then the blocking and major issues in one line each (rule, where, measured vs
required), then the numbered decisions they need to make. Point to `report.md` for the rest. Do not paste JSON.

## Failure modes

| Symptom | Action |
| --- | --- |
| `report` fails: a file is missing | Run the missing step (`cnc-dfm run`, the review) first |
| `previous_report` path wrong | The request is wrong; user item. Do not diff against a different run |
| Many issues are near-duplicates (same rule on four corners) | Expected: one issue per feature; summarise as "F-02.1 ×4" |
| Verdict `changes_required` but every issue is minor | Say so: cost and best-practice changes only |

## Exit criteria

All four outputs validate (`cnc-dfm check --schema report|generator_brief|diff FILE`), the sanity checks pass, and
your summary states the verdict, the blocking/major issues, the user items by number and, from iteration 2, the
resolved / persisting / new counts and any critical regression.
