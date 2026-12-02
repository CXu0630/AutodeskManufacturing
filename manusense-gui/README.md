# Manu-Sense GUI

A React app for the two users of the CNC manufacturability check, on top of a Python API:

- **Designer.** Step 1, *Part & intent*: paste CadQuery code or open a file (CadQuery `.py`, or STEP / IGES / STL / OBJ / PLY / OFF / GLB / 3MF converted to CadQuery), see the part in 3D, click faces, edges or points and say what must not change and why. Also describe the whole part: purpose, mating parts, material, maximum size, priorities. Step 2, *Check & fix*: see what the shop will flag, apply fixes that respect the labels, and compare with rev A.
- **Machinist.** Edit the shop profile that drives the checks and the price, read the designer's intent and what the designer agent changed, and confirm or override each flag with a note.

```
web/        React app (Vite + React + react-three-fiber)    ← the UI
app/api.py  FastAPI: build, analyze, fix, fix_all, taxonomy  ← the only thing the UI talks to
app/backend/  geometry, topology (picking + re-matching), intent rules, analyzer (`stub.py`), checks (team validator, `checks.py`), whole-part checks (`sanity.py`), cost (team cost model, shop quote), file conversion (`convert.py`), shop, samples
app/app.py  old Gradio prototype (kept as a fallback, see below)
```

## Run it

You need Python 3.10+ (3.12 recommended) and Node 18+ (`brew install node`).

```bash
cd manusense-gui
source .venv/bin/activate              # or: python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e "../validator[dev,review]" -e ../designer   # validator (+ its API review) and designer agent

cd web && npm install && npm run build # builds the React app into web/dist (once, or after UI changes)
cd ../app && python api.py             # open http://127.0.0.1:8000
```

**While working on the UI**, use two Terminal tabs so changes appear live:
```bash
cd manusense-gui/app && uvicorn api:app --reload --port 8000     # tab 1: API
cd manusense-gui/web && npm run dev                              # tab 2: open http://localhost:5173
```

The server needs no API keys. The paid features run only on each user's own keys, entered under **API keys** in the top bar: an AI provider (OpenAI or Anthropic) and its key for the designer agent and the validator review, and a conversion key for CAD and mesh files (issued as in `docs/cadena-cadquery-conversion.md`). So every run is billed to the person who started it. The browser keeps the keys for the tab, or on the computer if "Remember" is ticked, and sends them only on the paid calls as headers (`X-LLM-Provider`, `X-LLM-Key`, `X-Cadena-Key`). The server builds that request's client from them and keeps nothing (`backend/keys.py`); environment variables such as `OPENAI_API_KEY` are ignored by the GUI. Keys are never in the saved work or an export. Without a key, the matching buttons are disabled and say why; everything else works.

**After UI changes**, click through the app in headless Chrome (stale results, failed builds, pasted parts, file open, quote, whole-part checks, machinist limits and verdicts, export, reload; needs `pip install playwright`, Google Chrome, a built `web/dist` and `../usability/test-parts`): `python click_through.py` starts its own API and exits 1 on a FAIL. `--shots <dir>` saves screenshots.

A paste that replaces the whole editor (or fills an empty one) starts a new part: once it builds, it is rev A, titled "Custom part", with its own max size, and earlier labels, verdicts and notes are cleared. Typing changes are edits of the same part. Opening a file does the same, and names the part after the file. A converted CAD or mesh file is a reconstruction: the notice under the editor gives its largest deviation from the file, and Before/After compares against the conversion, not the original.

The browser keeps the work (code, rev A, labels, brief, verdicts, notes, shop form, AI change log) in `localStorage`, so a reload continues where it left off. Loading a sample starts over. **Settings:** "Export settings" (step 1, Design intent) saves the brief, the labels with their geometric fingerprints and the shop form, without the part; "Import settings…" brings them onto the current part; dropping a settings file on the Design intent panel (or in the dialog) does the same. Labels are matched by fingerprint as after a rebuild and listed with how they matched (exact, resized in place, moved by N mm, no match); exact and resized are ticked, moved ones are off by default, lost ones can't come in. A whole check file works too. **Hand-off:** "data (JSON)" exports the whole check; opening that file (Open file, `.json`) on another computer restores it, so the machinist can answer and send it back. Undo isn't available for AI changes in an opened file. ⌘/Ctrl+Enter in the editor checks the part; Esc leaves the editor. **Glossary** in the top bar explains the shop terms.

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

Options tagged *measurable* (`geometric` in the taxonomy) are about geometry the checker could measure; options tagged *note only* are text. **Neither is enforced yet:** labels reach the machinist and the designer agent as notes, and nothing blocks a change that moves a labelled face (the UI says so; Quill's lock check is planned). Rule for adding options: only make one measurable if the validator can measure it after a change.

Labels get unique ids, also after a reload or an import; a new label on the same face and property replaces the old one (no Locked + Prefer pair, no duplicates). Undo of an agent change restores the labels as they were. An import that leaves labels behind says which, on both steps and the Machinist screen. A paste over the whole editor asks whether it's a new revision of the current part (keeps labels and rev A, so Before/After shows the change) or a new part.

Shift-click (or Cmd/Ctrl-click) adds faces, edges or points of the same kind to the selection; **Select all like this** picks every face of the same kind and size (all holes of one radius and axis) or every edge of the same length. One label is added per selected item.

**Labels survive rebuilds.** Face and edge numbers change when code is edited, so each label stores a geometric fingerprint (surface type, direction, center, area or length, radius). `backend/topology.py` re-finds it after every rebuild and shows *re-attached (moved / reshaped)* or *lost*.

## API

| Endpoint | Does |
| --- | --- |
| `GET /api/samples`, `/api/taxonomy`, `/api/shop/default`, `/api/shops` | Reference data. `/api/shops`: each `../shops/*.yaml` profile with its machines, plus the auto-select choices |
| `GET /api/shop/defaults` | What an empty Machinist field means: the ruleset's limits, the cost profile's rates and stock prices (USD), the materials |
| `POST /api/convert {name, data: base64}` → `GET /api/convert/{job_id}` | Upload a CAD or mesh file to the conversion service; poll until `status` is `done` (with `code` and the deviation `report`) or `failed`. ~30 s warm, ~2 min cold |
| `POST /api/build {code, intents}` | Run CadQuery; return faces, edges and points for picking, plus re-matched intent targets |
| `POST /api/analyze {code, base_code, shop, intents, verdicts, material, quantity, envelope}` | Issue report (+ rev A report) with the part's shop quote at `quantity`. `verdicts` are keyed by each card's `key` (rule id, title, measured value), so cards of one rule are answered apart |
| `POST /api/fix_costs {same body}` | `{impacts: {issue id: USD or null}}`: each fix's cost change. Slow (a rebuild and a cost-model run per fix), so the UI calls it after analyze and shows "estimating…" meanwhile |
| `POST /api/review {same body}` | Analyze plus the validator's LLM review on the user's provider and key: `{report, usage}`. Slow and paid, so on demand only; 502 with the reason if it fails |
| `POST /api/fix {..., brief, issue_id}` / `POST /api/fix_all {..., brief}` | The designer agent's change for one card or every open card, from the validator agent's review of this version (409 if there is none): `{code, proposal, usage}` (+ `applied`). Minutes and paid; 502 with the reason (no key, nothing to fix, guard rejection) |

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
| Manufacturability checks | **Validator** (`../validator`, `backend/checks.py`): the full CNC milling ruleset, deterministic steps on every analyze; the validator agent's LLM review (on the user's key) runs from "Review with the validator agent". A review is kept per version of the part (code, shop, material, quantity; `checks.reviewed`): later checks of that version show the reviewed cards (in server memory: a restart clears them). A line above the cards says which: "Automatic checks only" or "Reviewed by the validator agent at HH:MM"; a reviewed version offers "Review again". Identical findings are merged into one card ("4 places"), and findings on the same faces into the most severe one, listed under "Same feature, also" (`related`). Each card has the rule id with must/recommended, where the feature is, and for ratio rules "To pass this rule:" with the target in mm, raised to the strictest limit of the same size among the feature's findings; corner cards give one radius that clears every corner limit and the shop's smallest cutter ("hole depth ≤ 20 mm, or hole diameter ≥ 3 mm"), worked out from the limit and the measurements (not a recommendation, and not from an agent). Above the cards, a verdict: "Not ready for the shop: N must-fix" (HIGH) or "Makeable: N recommendations". Items the validator can't settle: a measured fail it isn't sure of (low-confidence geometry, or a limit with no published source) becomes a MEDIUM card tagged *unconfirmed*, which the agent doesn't take; the rest are in `person_items` in plain words, grouped as *judge* (design intent, by eye; collapsed under the model) or *shop* (catalogs missing from the shop profile; on the Machinist screen). `user_items` keeps the validator's own summaries. The request tells the validator the blank is stock and the production volume is the brief's quantity. Before/After warns when holes or pockets were removed since rev A (`feature_counts`) and lists the cards fixed since rev A. Build errors give the script's line number. The Machinist screen's **Shop profile** picks what the part is checked against (`shop.profile`): *Custom* (the form's machine, axes and tools, converted to a profile; its limits become rule overrides, see Machinist limits), a shared profile `../shops/<id>.yaml` with one of its machines (its machines, end mills, drills and overrides shown read-only), or *Auto-select* (`../shops/presets/auto_select.py` picks a machine and tool set per part from generic or one shop's presets; the pick and any feature no preset tool cuts are in the notice). Custom is the default |
| What the shop's tools can't do | `sanity.tool_cards`, from the quote's tooling problems (`docs/cost-model.md`), all HIGH and before the rule cards: no end mill reaches the depth (TOOL-01), an opening narrower than the smallest end mill (TOOL-02), a hole no tool makes (TOOL-03), inside corners tighter than the smallest cutter (TOOL-04). So "Makeable" never sits above a quote that says no tool can do it |
| Whole-part checks | `backend/sanity.py`, before the validator's cards, all HIGH; when the part isn't one valid solid in mm (PART-01, -02, -03) only these show and nothing is priced: more or fewer than one solid (PART-01), an invalid or non-manifold solid (PART-02), under 2 mm across, i.e. drawn in metres or inches (PART-03), bigger than the machine's travel in any orientation (PART-04: the Custom form's travel, or the profile machine's `envelope_mm`), bigger than the brief's max size (PART-05). The agent isn't asked to fix these |
| Ghosted view | Every model viewer (step 1, Check & fix, Before/After, Machinist) has a Ghosted toggle, like Rhino's Ghosted display mode: every face shaded at about 40 % opacity (coloured ones, flagged, labelled or selected, at 70 %) and every edge drawn on top, so hidden faces and edges (a closed T-slot's groove, a deep slot's floor) can be read |
| Fix proposals | **The pipeline is always review, then fix.** Before the validator agent has reviewed this version, the only AI button is "Review with the validator agent"; after it, each card gets "Ask the agent to fix this" (whole-part cards say to change the code by hand) and "Fix all with the designer agent" and "Review again" are under the cards. The designer agent works from the reviewed brief and report, so findings the review dismissed aren't fixed and ones it promoted are; `/api/fix` and `/api/fix_all` answer 409 for a version with no review. A fix changes the code, so the new version needs its own review before the next fix. A rejected API key is reported in one sentence. While an agent runs (or a CAD file converts) a popup says what is happening, how long it has run, and that closing it doesn't stop the work; it closes itself when the work ends. **Designer agent** (`../designer`, `backend/designer.py`, on the user's provider and key: OpenAI by default, or Claude): an LLM answers the validator's (reviewed) brief with a whole-script code edit, checked by the designer's guard and rebuilt before it reaches the editor. The status line shows its reasons and trade-offs. Intents go to it as notes only: nothing blocks a fix that moves a labelled face, and labels aren't critical features yet. Fixes have no cost shown in advance. A one-card fix gets a brief with only that card's issues and a scope note. Each applied change is logged: the designer sees the diff with an Undo (a change restored from saved work, made in an earlier session, is a quiet "includes an earlier agent change" line with its time instead of the full box), the machinist a "Changes by the designer agent" list with the numbers it changed, the code diff on request and any Locked label that moved, and the export includes them. **Guard:** a change that adds a can't-make finding (PART-, TOOL-, U-01, or a new "not in this price" item) is not applied (502 with the reason; the run is still paid). Blind spot: a change that makes features unrecognisable (no cards at all) passes |
| Price | **Cost model** shop quote (`../cost-model`, rule estimator, `docs/shop-profile.md` "Shop quote") at the brief's quantity, all five materials: programming and setup per job, machining, loading, deburring and stock per piece, plus what it leaves out and anything it couldn't price (undercuts, turned parts). Process times from `../shops/fabricad.yaml`; the Machinist screen's machine rate, labour rate and stock $/kg replace its placeholder rates, whichever profile checks the part. The tooling is the checking shop's: the Custom form's tool table (Ø and reach) and **Drill sizes**, or the chosen profile's tools; the breakdown lists them (roughing, corners, drills, opening out), and what they can't do goes under "Not in this price" (no tool reaches, a hole no tool makes). The Custom form's drill sizes also go to the validator as `tools.drills_mm` (H-01). A chosen profile's own `costing` isn't used. No lead time is shown: nothing predicts it |
| Machinist limits | The Custom form's min wall, min drill and max drill depth become a rule override file (`checks.LIMITS`: W-01.1/.2 and H-06.1/.2, H-04, H-03.1). Empty = the ruleset's value, shown in grey |
| Export | "Download this check": a Markdown report for a supplier (plain verdict, review status, price with the tools assumed, issues with ISS id, rule, must/recommended, location and targets, the shop's calls and notes, labels in words with their positions and the import note, AI changes with the diff, the can't-judge and shop-missing lists, code) or all of it as JSON. Opening a check file asks before replacing the receiver's shop; the Machinist screen can open one too |
| Point labels, envelope, priorities | Captured and passed along; not enforced by the stub |
| Multi-user | One browser session; designer and machinist switch roles. Work is kept in that browser; the JSON export is the hand-off between computers |
| Machinist verdicts | Confirm, We can handle it (accepted: the card turns green), OK if they change… (stays open; the note says what), Needs discussion. Per card, with or without a note |

## The old Gradio app

`app/app.py` still runs (`python app.py`) and uses the same backend, but it has no design-intent screen. Keep it until the team is happy with the React app, then delete `app/app.py` and `app/ui/`.

## Pitfalls
- **Keys in headers go over plain HTTP.** Fine on 127.0.0.1; if the app is ever served to other machines, put it behind HTTPS first, or the keys cross the network readable.

- **CadQuery 2.5.2 segfaults on import if the `vtk` package is also installed.** The macOS `cadquery-ocp` 7.7.2 wheel ships its own VTK in `vtkmodules/`; a separate `vtk` (e.g. 9.6.2, left over from a CadQuery 2.8 venv) overwrites it. Fix: `pip uninstall vtk cadquery-ocp-proxy && pip install --force-reinstall --no-deps cadquery-ocp==7.7.2`.
- **A converted file is not the original.** CADENA reconstructs the shape; small holes are the usual loss. Over ~1 mm deviation the notice says so; the checks and price are for the reconstruction.
- **Fix savings from the rule cost model are not DFM effort.** It prices clamps, features and removed volume with the largest tool that fits, so a tighter corner or a thinner wall costs about the same. A fix changes the price by dollars only when it changes the feature or clamp count (e.g. removing the motor plate's side hole drops a drilling clamp: −$1.86).
- **CadQuery's `Shape.BoundingBox()` uses the shape's mesh once it has one.** Pricing meshes the part, so the bounding box then came out 0.018 mm larger, and a second `predict()` on the same shape priced the 72 mm³ slab as an extra −Z feature and clamp (+$2.24 on the sensor bracket). The cost model now computes exact bounding boxes (`cost-model` @ 2cb6111); `backend/cost.py` still passes `part.shape.copy()` so pricing never touches the cached part.
