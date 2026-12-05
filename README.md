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

## Run the app

You need Git, Python 3.12 and Node 18+ (on macOS: `brew install python@3.12 node`). Commands are for macOS/Linux; on Windows activate with `.venv\Scripts\activate`.

### 1. Get the code and install

```bash
git clone https://github.com/CXu0630/AutodeskManufacturing.git
cd AutodeskManufacturing
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r manusense-gui/requirements.txt
pip install -e "validator[dev,review]" -e "designer[dev]"
```

This installs CadQuery 2.5.2 (the same version as the Modal images), the Modal client, the GUI's server, the `cnc-dfm` validator and the `dfm-designer` agent. The cost model uses these and needs nothing more (only the trained model needs torch).

### 2. Run the GUI

```bash
cd manusense-gui/web && npm install && npm run build && cd ../..   # once, and after UI changes
cd manusense-gui/app && python api.py                              # open http://127.0.0.1:8000
```

The GUI runs the validator and the cost model itself. Try the demo part and test parts in [`usability/`](usability/README.md). The server needs no keys: the designer agent and AI review use your own OpenAI or Anthropic key, and opening CAD or mesh files uses a conversion key, both entered under **API keys** in the top bar. Without them those buttons are disabled; everything else works. Details, and running the UI with live reload: [`manusense-gui/README.md`](manusense-gui/README.md).

### 3. Run the parts from the command line

From the repo root, with `.venv` active:

```bash
cnc-dfm -C validator run --request fixtures/golden/mixed/request.yaml      # DFM check: probe + evaluate
cnc-dfm -C validator report --request fixtures/golden/mixed/request.yaml   # report.md, report.json, brief.json in validator/runs/golden-mixed/iter-1/
python cost-model/predict.py cost-model/examples/bracket.py --material steel --quote 10   # operations, price and a shop quote
```

These need keys (set them in the environment, never in the repo):

- **AI review and designer agent** (`OPENAI_API_KEY`, or `ANTHROPIC_API_KEY` with `--provider claude` / `--proposer claude`): `cnc-dfm-review` ([`docs/validator.md`](docs/validator.md#pipeline)) and `dfm-designer propose` ([`docs/designer.md`](docs/designer.md#run)).
- **CAD/mesh → CadQuery** (`CADENA_API_KEY`, issued by the team): `python cadena-cadquery-conversion/cadena_client.py part.step` ([`docs/cadena-cadquery-conversion.md`](docs/cadena-cadquery-conversion.md#using-it)).

### 4. Check the install

```bash
cd validator && python -m pytest && python tools/golden.py
```

`python tools/export_skills.py` (in `validator/`) builds the portable skills bundle in `validator/dist/`. To run Claude Code with Discord, use `./claude-discord.sh` (see [`DISCORD_SETUP.md`](DISCORD_SETUP.md)).
