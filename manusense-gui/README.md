# Manu-Sense GUI (Check-in 1 prototype)

One Gradio app, two roles: **Designer** and **Machinist**. Both look at the same part and the same flagged faces, and talk to each other per issue.

## Run

```bash
pip install -r requirements.txt
cd app
python app.py          # http://localhost:7860
```

## What's in it

**Start screen.** Pick a role. A Designer / Machinist toggle stays in the top bar, so you can switch at any time and keep the same part, notes and shop profile.

**Designer view**
- 01 Part: sample part, CadQuery code (editable), quantity, "keep fixed" design-intent locks.
- 02 Model: 3D view with problem faces colored by severity; unit cost, lead time, open issues and setups.
- 03 Issues: each flag in plain language, the shop limit it breaks, the code line, and a one-click fix with its cost impact. Focus an issue to see only its faces. Send a note to the machinist.
- 04 Before / after: rev A next to the current code, with the cost and lead-time change.

**Machinist view**
- 01 Your shop: axes, material, minimum wall, minimum drill, drill depth ratio, rate, tool library. Saving re-checks the designer's part against these limits.
- 02 Incoming part: same model, with setups, cycle time, tools and quote.
- 03 Flags to review: technical detail per flag (rule, faces, proposed change). Reply with Confirm / We can handle it / Needs discussion and a note. "We can handle it" turns the flag green for the designer, and "Apply all fixes" then leaves it alone.

## Working vs placeholder

| Part | Status |
| --- | --- |
| Role screen, toggle, both views, notes thread, verdicts | Working |
| CadQuery runs in a subprocess (30 s timeout), real B-rep faces, colored GLB | Working |
| Face highlighting tied to each issue | Working |
| Apply fix rewrites the parameter in the code and re-checks | Working |
| Shop profile drives the checks (try 5-axis on the motor plate) | Working |
| Checks themselves | **Stub**: rules over the two sample parts' parameters (`backend/stub.py`). Replace `analyze()` with Victor's analyzer; the JSON shape stays the same. |
| Cost and lead time | **Placeholder model** (rate × minutes + penalties). To be replaced with real quotes / machinist data. |
| Custom code | Geometry loads and renders; no checks until the real analyzer is connected. |
| Multi-user | State is per browser session; designer and machinist share it by switching roles, not across two computers yet. |

## Files

```
app/app.py            layout + event wiring
app/ui/theme.py       colors, type, CSS
app/ui/render.py      HTML for cards, metrics, compare table
app/backend/geometry.py  run CadQuery safely, faces, GLB export
app/backend/stub.py   stub analyzer (issue-report JSON), apply_fix
app/backend/shop.py   default shop profile
app/backend/samples.py   two sample parts with known CNC problems
```

## Contract additions (tell Victor)

On top of the agreed issue JSON, the UI also reads: `title`, `explanation_machinist`, `shop_verdict`, `suggested_fix.param`, `suggested_fix.new_value`, `suggested_fix.blocked_by_lock`, and `summary.high_count / setups / cycle_min / tools`.
