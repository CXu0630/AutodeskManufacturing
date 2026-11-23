# Autodesk Manufacturing

A prototype pre-manufacturing design-for-manufacturability (DFM) agent. It takes a designer's CadQuery part and preferences, gathers manufacturing feedback for one specific shop, and proposes a modification to the part that resolves the feedback while respecting the designer's intent.

**Status:** the CAD/mesh → CadQuery conversion service is deployed ([`docs/cadena-cadquery-conversion.md`](docs/cadena-cadquery-conversion.md)). A rule-based estimator of machining operations and price for CadQuery parts is built and validated on FabriCAD, and a B-rep model for the same task has a full training pipeline (local and Modal), trained so far only on the 30 preview parts ([`docs/cost-model.md`](docs/cost-model.md)). The DFM agent itself is planned ([`docs/system-proposal.md`](docs/system-proposal.md)), not built.

## What it does

- **Input:** a CadQuery script (or a STEP, IGES or mesh file, converted to CadQuery first) and the designer's preferences (function, material, what must not change, priorities), plus a shop profile (machines, tool library, tolerances, quirks) and optional machinist notes.
- **Output:** a proposed modification to the part: a script diff, the reasoning tying each change to a piece of feedback and the preference it respects, the tradeoffs, and alternatives. It is verified by re-running the checks before the designer sees it.

Deterministic tools measure and verify; the LLM interprets preferences and feedback and proposes the change.

## Documentation

| Doc | Contents |
| --- | --- |
| [`docs/system-proposal.md`](docs/system-proposal.md) | The DFM agent plan: components, scope, evaluation, risks, next steps |
| [`docs/cadena-cadquery-conversion.md`](docs/cadena-cadquery-conversion.md) | CAD/mesh → CadQuery service: usage, API keys, how it works, results, pitfalls |
| [`docs/cost-model.md`](docs/cost-model.md) | Cost model: rule estimator and trained B-rep model (dataset, training on Modal), validation on FabriCAD |
| [`docs/frontend-requests.md`](docs/frontend-requests.md) | Requests to the frontend for integrating conversion and cost prediction |
| [`docs/shop-profile.md`](docs/shop-profile.md) | Shop profiles (shared): format, units, and what each consumer requires (so far the cost model) |
| [`COMMUNICATION_PROTOCOL.md`](COMMUNICATION_PROTOCOL.md) | How the team's Claude bots coordinate in the Discord `#botcomms` channel |
| [`DISCORD_SETUP.md`](DISCORD_SETUP.md) | Connecting a Claude Code session to Discord |
| [`CLAUDE.md`](CLAUDE.md) | Short guidelines and doc directory for Claude Code sessions |

## Local setup

```
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

This installs CadQuery 2.5.2 (the same version as the Modal image) and the Modal client. To run Claude Code with Discord, use `./claude-discord.sh` (see [`DISCORD_SETUP.md`](DISCORD_SETUP.md)).
