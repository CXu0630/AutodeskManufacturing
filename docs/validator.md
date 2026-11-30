# CadQuery CNC DFM validator

## Purpose

A skill framework that lets an agent check a CadQuery part model against a CNC-milling DFM ruleset. Results go to two consumers:

1. **The user**: a readable report with a verdict, the issues, items that need their decision, and coverage gaps.
2. **A generator agent** that edits the model: a structured fix brief.

Division of responsibility:

- The **validator reports and never edits the model**.
- The **generator decides how to fix**. The validator tells it what is wrong, the rule data and parameters behind each issue, how much headroom it has on related rules, and what it must not change.
- **Decisions that belong to a human** (conflicts with locked critical features, missing inputs, assumption-based thresholds, ambiguous geometry) go to the user and never to the generator as work.

## Layout

The validator lives in [`validator/`](../validator/). Run `cnc-dfm` from there, or from anywhere with `cnc-dfm -C validator …`: request paths and `runs/` are relative to the working directory. **Paths in this doc, [`decisions.md`](decisions.md), [`coverage_plan.md`](coverage_plan.md) and [`ruleset_issues.md`](ruleset_issues.md) are relative to `validator/`**, except `docs/`, `.claude/` and `shops/`, which are at the repo root (from `validator/`, a request names a shared profile as `../shops/<shop>.yaml`). `.claude/` stays at the root because Claude Code only finds skills, agents and commands there.

## Sources of truth

| Path | Role | Editable? |
|---|---|---|
| `rules/cnc_milling_rules.yaml` | EARS ruleset v2.0 (canonical) | **No.** Log suspected errors in `docs/ruleset_issues.md` and tell the user. |
| `rules/cnc_milling_rules.schema.json` | Ruleset schema. Validate on every load and fail loudly if invalid. | No |
| `rules/overrides/*.yaml` | Per-shop threshold overrides, keyed by statement `id` (`schemas/override.schema.json`) | Yes. This is the only place thresholds change. |
| `shops/*.yaml` (repo root) | Shop profiles (`schemas/shop_profile.schema.json`; [`shop-profile.md`](shop-profile.md)): machines, tools, thread series, stock sizes, materials, the shop's override files | Yes. Never holds thresholds itself. |
| `schemas/*.schema.json` | Data contracts below | Change only with user sign-off after Checkpoint 1 |
| `docs/decisions.md` | Every non-obvious design choice, with its reason | Append-only log |
| `references/` | Source PDFs and `CNC_Milling_DFM_Rule_Matrix.xlsx` (human-readable matrix, not canonical; the YAML wins) | No |

Once `schemas/` exists, the schemas override the contract prose in this file. If they diverge, update this file.

### Ruleset fields this code relies on (verify against the file; don't trust this summary)

`id` (`A-02`, `H-03.1`), `rule_group` (the `.1`/`.2` suffix does **not** reliably mean `shall`/`should`: see `docs/ruleset_issues.md` R1), `feature` (selector vocabulary, `part` = whole part), `ears.{pattern,strength,subject,text}` (`subject` ∈ `part | drawing | part_model`), `applies_to.{materials,machines,material_detail}`, `check.kind` (`threshold, ratio, comparison, maximize, minimize, absence, presence, standard_size, enum_value, accessibility, collision, envelope, annotation, default_tolerance, tolerance_table, compound, manual`), `check.approx`, `check.exception`, `source_value`, `evaluation` (`geometry | geometry_with_inputs | annotation | material_data | manual`), `inputs_required`, `rule_type`, `rationale`, `provenance.{tier,assumption,primary,supporting}`, `open_items`.

`evaluation: material_data` (M-01.2 only) is handled by the `threshold` evaluator, reading the material's hardness (D-01).

## Architecture

```
.claude/                     # repo root
  skills/                    # canonical, PORTABLE skills (Agent Skills format)
    cnc-dfm-validate/        # entry point: orchestration procedure + exit criteria
    cadquery-geometry-probe/ # feature recognition, measurement, critical-feature binding
    cnc-dfm-rules/           # rule selection + deterministic evaluation
    cnc-dfm-review/          # agent judgment: review/manual rules, cross-checks, overrides
    cnc-dfm-report/          # user report, generator brief, iteration diff
    cnc-dfm-fix-brief/       # GENERATOR-side: how to read and honor a brief
  agents/                    # Claude Code-specific wiring (NOT portable)
    dfm-validator.md         # read-only on models; loads the validator skills
    cad-generator-stub.md    # test-only stand-in for the real generator
  commands/
    dfm-validate.md          # /dfm-validate <request.yaml>
validator/
  pyproject.toml             # `pip install -e "validator[dev]"`
  src/cnc_dfm/               # all deterministic logic; never calls an LLM
    ruleset.py                 # load, schema-validate, filter by material/machine, apply overrides
    request.py                 # load + validate ValidationRequest; resolve context (request, then shop profile)
    contracts.py               # schema validation, byte-stable JSON writing
    plan.py                    # planned status of every statement (implement / review-only / by design)
    recognizers.py             # data-only registry of what each recognizer produces (read by coverage)
    coverage.py                # `cnc-dfm coverage` → docs/coverage.md
    geometry/                  # model loading, recognizers, measurement, access, binding
    evaluate/                  # one evaluator per check.kind, registered in kinds.py (D-38)
    triage.py                  # status -> severity, critical escalation, conflicts, group collapse
    report/                    # report.md, report.json, brief.json, diff
    cli.py                     # `cnc-dfm` entry point
  rules/  schemas/  fixtures/  tests/  tools/  references/  runs/ (gitignored)
shops/  docs/                # repo root
```

**Layering:** skills call the `cnc-dfm` CLI, the CLI calls the package, and the package is pure and deterministic. All agent judgment lives in `cnc-dfm-review`, and its output is a JSON file that the report step reads. The review runs either in Claude Code (the `dfm-validator` subagent) or on the OpenAI or Anthropic API with `cnc-dfm-review`, from the separate package `src/cnc_dfm_review/` (D-59).

## Pipeline

```
intake -> probe -> bind critical features -> select rules -> evaluate
      -> agent review -> triage -> report + brief -> (next iteration) diff
```

| CLI | Reads | Writes (in `runs/<request_id>/iter-<n>/`) |
|---|---|---|
| `cnc-dfm probe --request R` | request, model | `features.json` |
| `cnc-dfm evaluate --request R` | request, `features.json`, ruleset, overrides | `results.json` |
| *(agent, via cnc-dfm-review)* | `results.json`, `features.json`, model source | `review.json` |
| `cnc-dfm-review --request R [--provider openai\|claude]` | the same, on an LLM API (`pip install -e "validator[review]"`; `OPENAI_API_KEY`, the default, or `ANTHROPIC_API_KEY`) | `review.json`, `review.log.jsonl` |
| `cnc-dfm report --request R` | all of the above | `report.json`, `report.md`, `brief.json` |
| `cnc-dfm diff --previous P --current C` | two `report.json` | `diff.json` (also merged into report) |
| `cnc-dfm run --request R` | | probe + evaluate (deterministic steps only) |
| `cnc-dfm coverage` | ruleset, evaluator/extractor registry | `docs/coverage.md`: each rule's status |

Model loading executes user Python. Run it in a subprocess with a timeout, and never in the agent's own process.

## Data contracts

Units are mm and degrees throughout. Use the vocabulary from the ruleset (`feature` values and `check.parameter` names), plus `position` for location. Never invent synonyms.

### ValidationRequest (input)

```yaml
schema: validation_request/1
request_id: plate-001
iteration: 1                        # >1 requires previous_report
previous_report: null               # path to prior report.json
model:
  path: models/sensor_plate.py      # CadQuery .py (or .step for geometry-only runs)
  entrypoint: build                 # callable -> cq.Workplane | cq.Shape, or a module-level variable name
  parameters: {}                    # optional kwargs for the entrypoint
  units: mm
context:
  shop_profile: shops/shop-a.yaml   # machines, tools, catalogs, materials, shop overrides
  material: {class: metal, detail: 6061-T6}       # class ∈ ruleset enums; tags / hardness_hrc from the shop material if unset
  machine:
    name: vf4                       # selects a shop machine; or give config: 3-axis | 3+2-axis | 5-axis
    setups: ["+Z", "-Z"]            # allowed access directions; omitted = shop machine, else derive from config
    envelope_mm: null               # [x, y, z]; omitted = shop machine
  general_tolerance_mm: 0.125
  rule_overrides: []                # applied after the shop profile's overrides
  inputs: {}                        # per-part inputs_required values (closed key set; see the schema)
options: {max_iterations: 3, assumption_policy: review, fingerprint_grid_mm: 1.0, binding_tolerance_mm: 0.5, timeout_s: 120}
critical_features: []               # see below
```

Precedence for anything both can give: request field, then shop profile, then nothing, which makes the dependent rules `not_evaluated`. The full field list (`blank`, `finish`, `production_volume`, `model.conversion_report`, …) is in `schemas/validation_request.schema.json`.

If the model file has its own notes (e.g. a `MANUFACTURING_NOTES` dict), the request wins. Report any disagreement between the two as a user item.

### Critical feature

```yaml
- id: CF-01
  name: bearing bore
  type: hole                        # ruleset feature vocabulary
  function: press fit, 608 bearing  # design intent, passed through verbatim
  locator:                          # how to find it again after the generator regenerates geometry
    point_mm: [20, 15, 0]           # required: a point on or inside the feature
    direction: [0, 0, 1]            # optional: axis or face normal
    selector: null                  # optional CadQuery selector on the final solid (brittle; tiebreaker only)
  model_parameters: [bore_d, bore_depth]   # names in the parametric model, if any
  locked: [hole_diameter, hole_depth, position]   # ruleset parameter names + `position`
  tolerances:
    - {parameter: hole_diameter, nominal: 22.0, upper: 0.021, lower: 0.0}   # or {parameter, fit: H7}
  thread: null                      # {spec: M5x0.8, depth_mm: 10, class: 6H, type: tapped}
  surface_finish_ra_um: null
  notes: ""
```

CadQuery has no persistent face naming, so face indices are **never** used as locators or put in briefs. Binding works by geometry: find the recognized feature that contains `point_mm` within a tolerance, matches `type`, and (if given) matches `direction`. The result is `bound`, `ambiguous` (with candidates) or `not_found`. Anything other than `bound` is a user item, and every rule on that critical feature becomes `not_evaluated`.

Rules whose `ears.subject` is `drawing` (tolerances, threads, callouts) are evaluated against critical-feature `tolerances`/`thread`/`surface_finish_ra_um` and `general_tolerance_mm`, because CadQuery solids carry no annotations.

### FeatureInventory (`features.json`)

- `part`: bounding box, volume, stock estimate, derived setups, part-level `parameters`, and `items` (presence of each absence/presence check item; null = unknown).
- `recognized_selectors`: the ruleset `feature` values whose recognizer ran. A rule on a feature not listed is `not_evaluated`, never `not_applicable`.
- `features[]`, each with:
  - `feature_id`: type plus a short hash of the rounded geometry. Stable for identical geometry.
  - `type` and `subtype`, plus `selectors`: every ruleset `feature` value the feature answers to. A rule applies when its `feature` is in `selectors`.
  - `location` (`point_mm`, `axis`).
  - `parameters` (ruleset names).
  - `access_directions`.
  - `adjacent_feature_ids`.
  - `confidence` ∈ `exact | heuristic | low`.
  - `uncertainty_mm`.
  - `critical_feature_id`.
  - `faces`: indices for this run only.
- `bindings[]`: per critical feature, its status and candidates.
- `unrecognized[]`: faces or regions no recognizer claimed. These are never silently ignored; each becomes a review item.

### RuleResult (`results.json`)

`{rule_id, rule_group, feature_id, status, measured, required, margin, uncertainty, reason, missing_inputs[], confidence}`

`status` takes one of these values:
- `pass`
- `fail`
- `review`: inside the margin band, low-confidence geometry, or a `manual` check
- `advisory`: a `maximize`/`minimize` check, which has no pass/fail
- `not_evaluated`: a missing input, an unsupported extractor, or a failed binding. Always give a reason.
- `not_applicable`: the feature is absent or `applies_to` filters the rule out. Keep these out of reports except in the counts.

### Review record (`review.json`, written by the agent)

- `decisions[]`: for each `review` result and each `manual` rule, `{rule_id, feature_id, decision: pass|fail|needs_user, rationale, evidence}`.
- `overrides[]`: any change to a deterministic `pass` or `fail`, with `{from, to, reason, evidence}`. Every override is shown to the user. The agent cannot override without evidence.
- `cross_checks[]`: `{quantity, script_value, independent_value, method, agree}`. At least 2 per run, made by a different method than the script (see the review skill).

### GeneratorBrief (`brief.json`)

```json
{
  "schema": "generator_brief/1",
  "request_id": "...", "iteration": 1, "model": {"path": "...", "parameters": {}},
  "status": "changes_required | clean | blocked_on_user",
  "context": {"material": {}, "machine": {}},
  "constraints": {
    "locked_features": [{"cf_id": "CF-01", "name": "...", "function": "...", "locator": {},
                          "model_parameters": [], "locked": {"diameter": 22.0}, "tolerances": []}],
    "global": ["material and machine are fixed", "stay inside envelope_mm"]
  },
  "issues": [{
    "issue_id": "fingerprint (stable across iterations)",
    "severity": "blocking | major | minor",
    "rule": {"id": "", "group": "", "ears_text": "", "strength": "", "rule_type": "",
             "rationale": "", "source_value": "", "provenance": {"tier": 1, "assumption": false}},
    "feature": {"feature_id": "", "type": "", "locator": {}, "measured_parameters": {},
                "model_parameters_hint": []},
    "check": {"kind": "", "parameter": "", "operator": "", "required": 0, "unit": "mm",
              "measured": 0, "margin": 0, "preferred_value": null},
    "related_rules": [{"rule_id": "", "feature_id": "", "parameter": "", "current_margin": 0}],
    "touches_critical_feature": null,
    "constraints_on_fix": []
  }],
  "advisories": [],
  "pending_user": {"count": 0, "summary": ["one line each; not actionable by the generator"]},
  "acceptance": ["no blocking or major issues", "no new issues", "locked parameters unchanged",
                 "all critical features bind"]
}
```

The brief gives **what and why, never how**: required values and rule data, but no fix strategies or code.
- `preferred_value` comes from the group's `.2` statement.
- `related_rules` lists every other applicable rule on the same feature or an adjacent feature, with its current margin, so the generator can see what a change might break. A typical case: widening a pocket to fix depth/width thins the neighbouring wall.

## Triage

| Condition | Severity | Routed to |
|---|---|---|
| `shall` fail, `rule_type` ∈ feasibility, limit | blocking | generator |
| `shall` fail, other `rule_type` | major | generator |
| `should` fail | minor | generator |
| `advisory` (maximize/minimize) | info | generator `advisories` + user |
| Any fail on a bound critical feature | one level higher (max blocking) | generator, with `constraints_on_fix` |
| Failing `check.parameter` is in that critical feature's `locked` list | **conflict** | **user only** |
| `ears.subject: drawing` fail (missing tolerance or callout data) | major | user only (generator edits geometry) |
| Fail on a rule with `provenance.assumption: true` | review (default; `assumption_policy` in config) | user |
| `review`, `not_evaluated`, binding failure, missing input | none | user, counted in `pending_user` |

- **Group collapse:** if a `shall` statement fails on a feature, every `should` statement in the same `rule_group` that checks the same parameter on that feature is not raised separately; its value becomes `preferred_value` on the `shall` issue.
- **Margin band:** if `|measured − limit| ≤ uncertainty + rule tolerance`, the status is `review`, not pass or fail.

**Verdict:** `pass`, `pass_with_advisories`, `changes_required` or `blocked_on_user`. The verdict is also reported with `pending_user_count` and a `regressions` flag.

## Iteration loop

- On `iteration > 1`, the report includes a diff of the issues: `resolved`, `persisting`, `new`, plus `critical_regressions`. A critical regression is any locked parameter that changed beyond tolerance, or a critical feature that no longer binds, and it is always blocking.
- The issue fingerprint is `rule_id` + (`cf_id`, or feature `type` + location snapped to a configurable grid, 1 mm by default). This is heuristic, so record match ambiguities in the diff rather than guessing.
- Orchestration (in `.claude/agents`/`commands`, not in the skills) stops when any of these holds:
  - the verdict is `pass` or `pass_with_advisories`;
  - `max_iterations` is reached (default 3);
  - there is no progress (the same fingerprint set twice in a row);
  - there is a critical regression;
  - only user items remain.

## Invariants

1. **Unknown is never pass.** Missing data, unrecognized geometry, an unsupported check kind or a failed binding gives `not_evaluated` or `review`, with a reason.
2. **Deterministic output.** The same request gives byte-identical `features.json`, `results.json` and `brief.json`: sorted keys, stable IDs, lengths rounded to 0.001 mm and angles to 0.01°, and no timestamps in those files.
3. **The validator is read-only on models.** The validator subagent has no write access outside `runs/`.
4. **Every issue traces** to a `rule_id` and its `source_value`. No free-floating advice.
5. **Locked parameters are never generator work.** Conflicts go to the user.
6. **Script numbers aren't independent evidence.** The review skill cross-checks them by other means.
7. **Don't invent rules or thresholds.** Use the ruleset plus overrides only. If a check needs a value the ruleset lacks, mark it `not_evaluated` and log it in `docs/coverage.md`.
8. **The validator never sees the generator's reasoning.** Its inputs are the model, the request and the previous report.

## Skills: authoring and portability

- Follow the Agent Skills format: folder name = `name` (lowercase, hyphens). The `description` says what the skill does and when to use it, because that text triggers it. Before finalizing frontmatter, check the current spec (agentskills.io) and the Claude Code skills docs.
- Keep each SKILL.md under ~500 lines. Put depth in `references/` and runnable helpers in `scripts/`. Reference files by paths relative to the skill folder.
- **Portability:** SKILL.md bodies name no Claude Code-specific tools, subagents or slash commands. Describe actions generically ("run", "read the file"), and give commands as `cnc-dfm …` or `python scripts/…`. Claude Code wiring lives only in `.claude/agents` and `.claude/commands`.
- Write skills as **expert procedures**, not API docs. Cover when to distrust the script, the common false positives of each recognizer, how to choose between review and fail, and how to phrase things for the user versus the generator.
- `tools/export_skills.py` builds `dist/cnc-dfm-skills/`: all skills, vendored `cnc_dfm`, `requirements.txt` and an INSTALL.md. It must run outside this repo; test it in a clean venv.

## Environment

- Code must run on **macOS and Windows**:
  - Use no symlinks and `pathlib` everywhere.
  - Don't use POSIX-only shell syntax in skills or docs; give `python …` / `cnc-dfm …` commands.
  - Use LF line endings via `.gitattributes`.
- Python 3.12 and CadQuery 2.5.2, matching `requirements.txt` and the conversion service. Install with `uv venv --python 3.12 .venv` then `uv pip install --python .venv/bin/python -e ".[dev]"` (`.venv\Scripts\python` on Windows).
- Commands: `pytest`, `ruff check .`, `ruff format .`, `cnc-dfm coverage`.

## Testing

- **Evaluators:** unit tests on hand-written feature inventories (no CadQuery), with below, at and above the threshold for every check kind, plus `approx` and `exception` handling.
- **Recognizers:** small CadQuery fixtures per feature type, with known parameters. Include known false-positive traps: an external fillet vs. an internal corner, a counterbore vs. two holes, a through vs. a blind hole, a chamfer vs. draft, and a thin wall with no cut that directly creates it.
- **Golden runs** (`fixtures/golden/`): full request, then the expected `results.json`/`brief.json`. Required cases:
  - clean part;
  - mixed pass/fail/review;
  - critical feature in conflict;
  - binding failure;
  - missing input;
  - the same part under 3-axis vs. 5-axis;
  - a two-iteration regression (a fix that creates a new issue);
  - a locked parameter changed between iterations.
- **Determinism test:** run twice and diff the bytes.
- **Schema tests:** every example and every output validates.
- **Coverage:** `docs/coverage.md` lists every statement as `implemented`, `not_evaluated_by_design` (with the reason) or `gap`. A `gap` must never produce `pass`.

## Working norms

- Use the task list for multi-step work. Commit at the end of each phase with a descriptive message.
- Before building a recognizer, check `cnc-dfm coverage` and prioritize by the number of `shall` geometry rules it unlocks.
- When unsure, write the question and your provisional choice in `docs/decisions.md` and flag it in your summary. Don't guess silently.
- Don't change `schemas/` after Checkpoint 1 without asking.
- Prior art in this repo: `cadena-cadquery-conversion/test_parts.py` (20 machined parts, 4 with labelled defects) and `cadena-cadquery-conversion/examples/*/cadquery_mm.py` (converted programs that expose a module variable `result`). Reuse them as fixtures; don't import from the conversion service. Missing features in converted parts (e.g. the flange's 2 lost bolt holes) are reconstruction errors, not DFM issues.
