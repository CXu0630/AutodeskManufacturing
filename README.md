# Autodesk Manufacturing

A prototype pre-manufacturing design-for-manufacturability (DFM) agent. It takes a designer's CadQuery part and preferences, gathers manufacturing feedback for one specific shop, and proposes a modification to the part that resolves the feedback while respecting the designer's intent.

**Status:** the CAD/mesh → CadQuery conversion service is deployed ([`docs/cadena-cadquery-conversion.md`](docs/cadena-cadquery-conversion.md)). The DFM validator is built ([`docs/validator.md`](docs/validator.md)): it checks a CadQuery or STEP part against the CNC milling ruleset for a shop profile and writes a report and a generator brief (`cnc-dfm run`, `cnc-dfm report`, or `/dfm-validate` in Claude Code). A rule-based estimator of machining operations and price for CadQuery parts is built and validated on FabriCAD, and a B-rep model for the same task has a full training pipeline (local and Modal), trained so far only on the 30 preview parts ([`docs/cost-model.md`](docs/cost-model.md)). Preference interpretation and the modification proposer ([`docs/system-proposal.md`](docs/system-proposal.md)) are not built.

## What it does

- **Input:** a CadQuery script (or a STEP, IGES or mesh file, converted to CadQuery first) and the designer's preferences (function, material, what must not change, priorities), plus a shop profile (machines, tool library, tolerances, quirks) and optional machinist notes.
- **Output:** a proposed modification to the part: a script diff, the reasoning tying each change to a piece of feedback and the preference it respects, the tradeoffs, and alternatives. It is verified by re-running the checks before the designer sees it.

Deterministic tools measure and verify; the LLM interprets preferences and feedback and proposes the change.

## Documentation

| Doc | Contents |
| --- | --- |
| [`docs/system-proposal.md`](docs/system-proposal.md) | The DFM agent plan: components, scope, evaluation, risks, next steps |
| [`docs/cadena-cadquery-conversion.md`](docs/cadena-cadquery-conversion.md) | CAD/mesh → CadQuery service: usage, API keys, how it works, results, pitfalls |
| [`docs/validator.md`](docs/validator.md) | CNC DFM validator: contracts, pipeline, triage, iteration loop, invariants. Decisions in [`docs/decisions.md`](docs/decisions.md), coverage in [`docs/coverage.md`](docs/coverage.md) |
| [`docs/cost-model.md`](docs/cost-model.md) | Cost model: rule estimator and trained B-rep model (dataset, training on Modal), validation on FabriCAD |
| [`docs/frontend-requests.md`](docs/frontend-requests.md) | Requests to the frontend for integrating conversion and cost prediction |
| [`docs/synthetic-data.md`](docs/synthetic-data.md) | Synthetic training parts for the cost model: generator, labels, FabriCAD matching |
| [`docs/shop-profile.md`](docs/shop-profile.md) | Shop profiles (`shops/*.yaml`), shared by the validator and the cost model |
| [`docs/conflicts.md`](docs/conflicts.md) | Inconsistencies between components, with status |
| [`COMMUNICATION_PROTOCOL.md`](COMMUNICATION_PROTOCOL.md) | How the team's Claude bots coordinate in the Discord `#botcomms` channel |
| [`DISCORD_SETUP.md`](DISCORD_SETUP.md) | Connecting a Claude Code session to Discord |
| [`CLAUDE.md`](CLAUDE.md) | Short guidelines and doc directory for Claude Code sessions |

## Local setup

```
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
uv pip install --python .venv/bin/python -e "validator[dev,review]" -e "designer[dev]"  # validator (cnc-dfm, cnc-dfm-review on the Anthropic API), designer agent; the cost model uses the validator too
```

This installs CadQuery 2.5.2 (the same version as the Modal image), the Modal client and the `cnc-dfm` validator. Check it with `cd validator && ../.venv/bin/python -m pytest` and `../.venv/bin/python tools/golden.py`; `python tools/export_skills.py` (in `validator/`) builds the portable skills bundle in `validator/dist/`. To run Claude Code with Discord, use `./claude-discord.sh` (see [`DISCORD_SETUP.md`](DISCORD_SETUP.md)).
