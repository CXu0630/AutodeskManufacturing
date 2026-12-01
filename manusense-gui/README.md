# Manu-Sense GUI

A React app for the two users of the CNC manufacturability check, on top of a Python API:

- **Designer.** Step 1, *Part & intent*: paste CadQuery code, see the part in 3D, click faces, edges or points and say what must not change and why. Also describe the whole part: purpose, mating parts, material, maximum size, priorities. Step 2, *Check & fix*: see what the shop will flag, apply fixes that respect the labels, and compare with rev A.
- **Machinist.** Edit the shop profile that drives the checks, read the designer's intent, and confirm or override each flag with a note.

```
web/        React app (Vite + React + react-three-fiber)    ← the UI
app/api.py  FastAPI: build, analyze, fix, fix_all, taxonomy  ← the only thing the UI talks to
app/backend/  geometry, topology (picking + re-matching), intent rules, analyzer (`stub.py`), checks (team validator, `checks.py`), cost (team cost model), shop, samples
app/app.py  old Gradio prototype (kept as a fallback, see below)
```

## Run it

You need Python 3.10+ (3.12 recommended) and Node 18+ (`brew install node`).

```bash
cd manusense-gui
source .venv/bin/activate              # or: python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e "../validator[dev,review]" -e ../designer   # validator (+ its API review) and designer agent
export OPENAI_API_KEY=...              # both agents: designer fixes and the validator review button
# or: export DFM_PROVIDER=claude ANTHROPIC_API_KEY=...   (or `ant auth login`). Never commit keys

cd web && npm install && npm run build # builds the React app into web/dist (once, or after UI changes)
cd ../app && python api.py             # open http://127.0.0.1:8000
```

**While working on the UI**, use two Terminal tabs so changes appear live:
```bash
cd manusense-gui/app && uvicorn api:app --reload --port 8000     # tab 1: API
cd manusense-gui/web && npm run dev                              # tab 2: open http://localhost:5173
```

**After UI changes**, click through the designer flow in headless Chrome (stale results, failed builds, pasted parts; needs `pip install playwright`, Google Chrome, a built `web/dist` and `../usability/test-parts`): `python click_through.py` starts its own API and exits 1 on a FAIL. `--shots <dir>` saves screenshots.

A paste that replaces the whole editor (or fills an empty one) starts a new part: once it builds, it is rev A, titled "Custom part", with its own max size, and earlier labels, verdicts and notes are cleared. Typing changes are edits of the same part.

## Design intent: what a designer can say

Each label is **selection × what must hold × how strict**, plus a free-text **why**. The vocabulary lives in one place, `app/backend/intent.py`, and is served to the UI at `/api/taxonomy`. Edit it there and the dropdowns update.

| Selected | What must hold |
| --- | --- |
| Flat face | Position fixed · Size fixed · Keep clear · Functional surface (sealing, sliding, cosmetic, bearing) |
| Round face (hole, boss, fillet) | Diameter fixed (+ fit) · Position fixed · Depth can change · Functional surface |
| Edge | Length fixed · Must stay sharp · May be rounded up to R… · Position fixed |
| Point | Position fixed |
| Whole part | Purpose · mates with · quantity · material (+ locked) · max size · ranked priorities |

How strict: **Locked** (fix is blocked) · **± Tolerance** (blocked if the change exceeds it) · **Prefer** (allowed, shown as a trade-off) · **Free**.

Options marked *checked* are enforced: a fix that would change a locked face or edge is blocked, and the designer and machinist both see why. Options marked *note* are passed to the machinist and the agent but not measured. Rule for adding options: only make one *checked* if the validator can measure it after a change.

**Labels survive rebuilds.** Face and edge numbers change when code is edited, so each label stores a geometric fingerprint (surface type, direction, center, area or length, radius). `backend/topology.py` re-finds it after every rebuild and shows *re-attached (moved / reshaped)* or *lost*.

## API

| Endpoint | Does |
| --- | --- |
| `GET /api/samples`, `/api/taxonomy`, `/api/shop/default`, `/api/shops` | Reference data. `/api/shops`: each `../shops/*.yaml` profile with its machines, plus the auto-select choices |
| `POST /api/build {code, intents}` | Run CadQuery; return faces, edges and points for picking, plus re-matched intent targets |
| `POST /api/analyze {code, base_code, shop, intents, verdicts, material}` | Issue report (+ rev A report) with the part's cost; fixes marked `cost_pending` |
| `POST /api/fix_costs {same body}` | `{impacts: {issue id: USD or null}}`: each fix's cost change. Slow (a rebuild and a cost-model run per fix), so the UI calls it after analyze and shows "estimating…" meanwhile |
| `POST /api/review {same body}` | Analyze plus the validator's LLM review on `DFM_PROVIDER`: `{report, usage}`. Slow and paid, so on demand only; 502 with the reason if it fails |
| `POST /api/fix {..., brief, issue_id}` / `POST /api/fix_all {..., brief}` | The designer agent's change for one card or every open card: `{code, proposal, usage}` (+ `applied`). Minutes and paid; 502 with the reason (no key, nothing to fix, guard rejection) |

The API is stateless: the browser sends everything each time.

### LLM usage and cost

Each generation (`/api/fix`, `/api/fix_all`, `/api/review`) returns a `usage` block, summed over every API call it made, or `null` when it made none:

```json
{"provider": "openai", "model": "gpt-5", "calls": 6, "input_tokens": 12300, "cached_input_tokens": 8000,
 "output_tokens": 4500, "reasoning_tokens": 3000, "cost_usd": 0.051375, "price_note": null}
```

- `input_tokens` includes `cached_input_tokens`; `output_tokens` includes `reasoning_tokens`. Cost = (input − cached) × input price + cached × cached price + output × output price.
- Claude: `input_tokens` = input + cache reads + cache writes, `cached_input_tokens` = cache reads, `reasoning_tokens` = `null` (thinking is billed inside output and not reported apart).
- Prices are in `app/backend/llm_pricing.py`, each with its source URL and the date checked. A model not in the table gets `cost_usd: null` and `price_note: "price not in table"` (today: `claude-opus-5-5`). Add a price only from the provider's page.
- Every generation that made API calls, including failed ones (502), appends a row to `runs/llm_usage.csv` (git-ignored): timestamp, endpoint, part, request id, issue card ids, outcome, then the usage fields.
- The UI shows the last generation under the status line (it stays until the next generation, also when the fix clears every card) and in the *AI cost* metric (price, then tokens in and out), and the cost, runs and tokens since the page loaded in the top bar. Hover any of them for the full breakdown. Failed generations count only in the CSV. To plug in the real pipeline (Victor's generator, Perrin's validator, Chloe's converter), replace the calls inside `backend/`. The UI and the endpoints stay the same.

## Working vs placeholder

| Part | Status |
| --- | --- |
| Role screen, designer two-step flow, machinist view, notes and verdicts | Working |
| Face / edge / point picking, labels, part brief, labels shown to the machinist | Working |
| Locked labels block conflicting fixes; label re-matching after rebuild | Re-matching working. Blocking applies only to stub fixes, and the validator suggests none, so no fix is blocked now. Labels aren't sent to the validator as critical features yet |
| Manufacturability checks | **Validator** (`../validator`, `backend/checks.py`): the full CNC milling ruleset, deterministic steps on every analyze; the LLM review (`DFM_PROVIDER`) runs from the "Review with the validator agent" button. Identical findings are merged into one card ("4 places"). Items the validator can't settle are listed in the notice and, one string each, in the report's `user_items`; the React app shows them as one collapsed line ("N items need a person's judgment", Show/Hide). The Machinist screen's **Shop profile** picks what the part is checked against (`shop.profile`): *Custom* (the form's machine, axes and tools, converted to a profile; its min wall / min drill / drill depth limits aren't used, because thresholds belong in rule overrides, D-33), a shared profile `../shops/<id>.yaml` with one of its machines, or *Auto-select* (`../shops/presets/auto_select.py` picks a machine and tool set per part from generic or one shop's presets; the pick and any feature no preset tool cuts are in the notice). Custom is the default |
| Fix proposals | **Designer agent** (`../designer`, `backend/designer.py`, on `DFM_PROVIDER`: OpenAI by default, or Claude): an LLM answers the validator's brief with a whole-script code edit, checked by the designer's guard and rebuilt before it reaches the editor. The status line shows its reasons and trade-offs. Intents go to it as notes only: nothing blocks a fix that moves a labelled face, and labels aren't critical features yet. Fixes have no cost shown in advance |
| Cost | **Cost model** (`../cost-model`, rule estimator) with `../shops/fabricad.yaml` rates: per piece, aluminium and steel only. The Machinist screen's rate fields aren't used, and neither is a chosen profile's `costing` (the shared profiles all copy FabriCAD's today). Fix savings = cost model on the fixed code minus now |
| Lead time | **Placeholder**: 5 days. Nothing predicts lead time |
| Point labels, envelope, priorities | Captured and passed along; not enforced by the stub |
| Multi-user | One browser session; designer and machinist switch roles |

## The old Gradio app

`app/app.py` still runs (`python app.py`) and uses the same backend, but it has no design-intent screen. Keep it until the team is happy with the React app, then delete `app/app.py` and `app/ui/`.

## Pitfalls

- **CadQuery 2.5.2 segfaults on import if the `vtk` package is also installed.** The macOS `cadquery-ocp` 7.7.2 wheel ships its own VTK in `vtkmodules/`; a separate `vtk` (e.g. 9.6.2, left over from a CadQuery 2.8 venv) overwrites it. Fix: `pip uninstall vtk cadquery-ocp-proxy && pip install --force-reinstall --no-deps cadquery-ocp==7.7.2`.
- **Fix savings from the rule cost model are not DFM effort.** It prices clamps, features and removed volume with the largest tool that fits, so a tighter corner or a thinner wall costs about the same. A fix changes the price by dollars only when it changes the feature or clamp count (e.g. removing the motor plate's side hole drops a drilling clamp: −$1.86).
- **CadQuery's `Shape.BoundingBox()` uses the shape's mesh once it has one.** Pricing meshes the part, so the bounding box then came out 0.018 mm larger, and a second `predict()` on the same shape priced the 72 mm³ slab as an extra −Z feature and clamp (+$2.24 on the sensor bracket). The cost model now computes exact bounding boxes (`cost-model` @ 2cb6111); `backend/cost.py` still passes `part.shape.copy()` so pricing never touches the cached part.
