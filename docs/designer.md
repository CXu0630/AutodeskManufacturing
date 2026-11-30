# Designer agent

Answers the validator's generator brief: proposes a change to the CadQuery model that resolves the DFM issues while respecting locked critical features, then writes the next ValidationRequest for the validator to re-check. This is step 5 of [`system-proposal.md`](system-proposal.md); the validator ([`validator.md`](validator.md)) is steps 2, 3 and 6.

**Status:** built; tested with scripted clients for both providers and live with OpenAI (`gpt-5`); not yet run live with Claude. `--proposer openai` (the default) or `--proposer claude` runs a model with the tools below; `--proposer none` runs the pipeline end to end and proposes nothing.

## How the LLM proposer works

`agent.py` holds everything provider-neutral: the tools, the prompts, tool execution (every call is validated against its JSON schema), submission and logging. Each provider module only runs the request loop:

| `--proposer` | Module | API | Default model | Key |
| --- | --- | --- | --- | --- |
| `openai` | `openai_proposer.py` | Responses API; state kept server-side with `previous_response_id` (`store=True`); renders returned as images inside function outputs; `reasoning.effort` | `gpt-5` | `OPENAI_API_KEY` |
| `claude` | `claude_proposer.py` | Messages API, streaming; adaptive thinking, effort, server-side refusal fallback, prompt caching | `claude-opus-5-5` | `ANTHROPIC_API_KEY` or `ant auth login` |

The tools run in this process because they need local CadQuery, the validator and the cost model. The model gets the brief, the numbered source, the current parameters, the designer's notes (`--notes`) and a first render, with the system prompt plus [`cnc-dfm-fix-brief`](../.claude/skills/cnc-dfm-fix-brief/SKILL.md) as its procedure. It inspects the part, tries candidates and calls `submit_proposal`. The guard checks the submission and the candidate must build; a rejected submission goes back to the model with the reasons. It stops after `--max-turns` (40).

A candidate is the original or the draft source (the model's working copy) plus parameter changes. Every candidate is built by the validator's own loader, in a separate `python -I` process with a timeout, so code the model writes never runs in the designer's process.

| Tool | Gives the model |
| --- | --- |
| `render_views` | Up to 4 views in one PNG: top, bottom, front, back, right, left (orthographic, with world-coordinate mm axes; visible edges solid, hidden edges dashed; z-buffered shading, deeper surfaces darker) and iso, iso_back. Issue locations are marked with their rule id |
| `section_view` | Cuts at 1 to 4 offsets along x, y or z, filled with mm axes; returns the section areas |
| `measure_line` | Exact solid segments along a line (ray casting): wall, web and floor thickness, hole depth |
| `inspect_features` | The validator's recognized features with measured parameters, locations, access directions, adjacency and critical-feature bindings |
| `evaluate_candidate` | The validator's deterministic checks (probe, evaluate, report; no agent review) on a candidate: verdict, each issue marked persisting or NEW, resolved ids, critical regressions |
| `estimate_cost` | Unit cost and time from `cost-model/` (`rule` model), to rank alternatives |
| `build_part` | Validity, volume, bounding box |
| `view_source`, `edit_source`, `reset_source` | The draft: exact-match string replacement; an edit that doesn't parse is refused |
| `submit_proposal` | The final proposal |

Every tool call and every image the model saw is saved under `runs/<id>/iter-<n>/designer/` (`log.jsonl`, `view-NNN.png`), so a reviewer can see what the decision was based on.

## Two kinds of change

A proposal can carry either or both:

- **Parameter changes:** new values for the entrypoint's keyword arguments. The next request carries them in `model.parameters`, and the validator rebuilds the part by calling the entrypoint with them. The model file is unchanged. Prefer this; the guard can check it fully.
- **Code edit:** the complete edited model source, for a fix that no parameter expresses (a fillet the script never makes, a hard-coded dimension). It is written to `runs/<id>/iter-<n+1>/model.py` and the next request's `model.path` points there; the original file is never overwritten. Parameter changes then apply to the edited source and may introduce new parameters (`old: None`).

The guard checks only that a code edit parses, still defines the entrypoint, and keeps every locked parameter with its default. A code edit that moves a locked feature another way (e.g. a changed literal) is caught one iteration later: the validator re-binds critical features and reports a `critical_regression`, which is always blocking.

## Contract

| | File | Schema |
| --- | --- | --- |
| In | `runs/<request_id>/iter-<n>/brief.json` | `validator/schemas/generator_brief.schema.json` |
| In | the request and its model script | `validation_request.schema.json` |
| Out | next request: same `request_id`, `iteration + 1`, `previous_report`, merged `model.parameters`; with a code edit, `model.path` = `runs/<id>/iter-<n+1>/model.py` | `validation_request.schema.json` |
| Out | edited model script (code edit only) | |
| Out | proposal JSON (`designer_proposal/0`): parameter changes and the code edit (as a unified diff), each citing brief `issue_id`s, tradeoffs, up to 2 alternatives, assumptions, unresolved issues | `dfm_designer/proposal.py` (no JSON schema yet) |

The validator never reads the proposal; it sees only the model and the request. The generator-side rules are in [`.claude/skills/cnc-dfm-fix-brief/SKILL.md`](../.claude/skills/cnc-dfm-fix-brief/SKILL.md).

## Layout

`designer/src/dfm_designer/`:

| Module | Does |
| --- | --- |
| `brief.py` | Loads and validates the brief; `work_list()` keeps issues (sorted by severity), advisories, locked model parameters and global constraints. `pending_user` is dropped: it is never designer work |
| `model.py` | Current parameter values: the entrypoint's literal keyword defaults (read with `ast`, never executed), overridden by `request.model.parameters` |
| `proposal.py` | `Change`, `CodeEdit` (full source; `diff()` for display), `Proposal` |
| `proposer.py` | `Proposer` protocol, `NoChangeProposer`, and the `--proposer` registry |
| `agent.py` | Provider-neutral core: tool definitions, prompts, tool execution, submission handling, logging |
| `openai_proposer.py`, `claude_proposer.py` | The request loop for each provider |
| `workspace.py` | The tools: candidates (original or draft + changes), cached builds and evaluations |
| `geometry.py` | Build via the validator's loader, projections, sections, ray casting |
| `guard.py` | Deterministic checks before anything is sent. Parameters: not locked, exist (in the edited source if there is a code edit), `old` matches the model (`None` for a new one). Code edit: parses, keeps the entrypoint and every locked parameter's default. Every change cites a brief issue; at most 2 alternatives |
| `request.py` | Builds and schema-validates the next request; writes it and, for a code edit, the edited model |
| `cli.py` | `dfm-designer propose` |

## Run

From the repo root, after `pip install -e "validator[dev]" -e "designer[dev]"`, with `OPENAI_API_KEY` set in your environment (or `ANTHROPIC_API_KEY` for `--proposer claude`). Never put a key in the repo or a chat:

```
cnc-dfm -C validator run --request R && cnc-dfm -C validator report --request R
dfm-designer -C validator propose --request R --out runs/<id>/iter-2/request.yaml --proposal runs/<id>/iter-1/proposal.json \n  --notes "weight matters more than cost; the dowel and M4 thread mate with the sensor housing"
```

Options: `--proposer`, `--notes` (text, or `@file`), `--model`, `--effort`, `--max-turns`, `--log-dir`. Each run calls the paid API; a run is typically several to a few dozen turns, and each image costs tokens.

Paths are relative to `validator/`, as with `cnc-dfm`. Exit codes: 0 request written; 1 the proposer failed (no credentials, API error, refusal, no submission), the guard rejected the proposal, or an input is invalid; 2 nothing to do (brief not `changes_required`, or no changes). Tests: `pytest designer`.

## Pitfalls

- Most brief issues have an empty `model_parameters_hint` (e.g. every pocket-corner issue on the sensor plate). The proposer has to map a feature's `locator` to the parameter that drives it from the model source.
- Parameters are the entrypoint function's keyword defaults. A module-level script (`result = ...`, `part = ...`: GUI and converted parts) has none, so the designer can only make a code edit; its UPPERCASE constants are edited in the source.
- The workspace compares candidates with `runs/<id>/iter-<n>/report.json` under the agent's `runs_dir` (default `runs/` in the working directory). A caller outside the CLI layout, like the GUI, writes the report there first and passes `runs_dir`.
- A code edit is a whole file, not a patch, so there is nothing to mis-apply; show it to people with `CodeEdit.diff()`.
- `evaluate_candidate` runs only the deterministic validator steps. Items the validator's agent review would settle stay `review` and go to the user, so its verdict can be stricter than the real next iteration's.
- Issue ids include the location snapped to 1 mm. A fix that moves a feature can show the same issue as resolved plus NEW.
- The cost model doesn't price DFM effort (corner radii, wall thickness, reach), so `estimate_cost` ranks alternatives only by volume and handling.
- With `--proposer openai`, requests are stored by OpenAI (`store=True`) so each turn can chain on the previous one; check that this fits your data policy before sending parts that aren't yours to share.
- `--effort` values differ by provider: OpenAI models accept a subset (e.g. `low`, `medium`, `high`); an unsupported value returns an API error.
- On Windows, set `PYTHONUTF8=1` before `cnc-dfm --help`; its help text has characters cp1252 can't print.
