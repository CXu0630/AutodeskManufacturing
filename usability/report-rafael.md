# Usability test: "Rafael" (senior DFM engineer, power user)

App: Manu-Sense at http://127.0.0.1:8000, branch `pcw-zephyr` @ 990f5ed, 2026-12-01. Screenshots and raw reports (`t1_results.json`, `e_results.json`, `e2_results.json`) are in the session scratchpad, `usability-rafael/`.

## Summary
Rafael's verdict: "Fast, and it catches every seeded defect, but I couldn't hand its output to a supplier or trust a green light in a review." It said "Ready for the shop" for two disjoint solids, quoted a plain block at $0.00, and passed a part whose locked datum and ±0.01 hole had just changed. Rule IDs only appear on the Machinist screen. There is no export and nothing persists.

Scores (1–5): throughput 4 · traceability 2 · correctness on edge cases 2 · intent enforcement 1 · reporting/export 1

## Task by task
**1. Throughput (parts 00–09).** All ten in 39.6 s through the UI: build 0.4 s, analyze 1.9–2.9 s, about 4 s per part, 4 actions each (Step 1 tab, select all and paste, Build model, Check part). No file upload, drag-drop, batch mode or keyboard shortcut; Tab can't leave the code box. Every result matches `test-parts/README.md`.

**2. Traceability.**
- Designer cards: severity, ISS number, EARS text, "Yours X / Shop limit Y".
- Missing on designer cards: rule ID, source, margin, units on ratios ("Yours 15, Shop limit <= 10", "Yours 0.167 >= 1.3"). Shall/should only as a word in the prose, plus HIGH/MEDIUM.
- The Machinist screen shows rule ID, shall/should, margin and face IDs, plus "Proposed = null".
- Person-judgment items are mostly noise: 11–34 per part, about 10 identical boilerplate lines every time (E-02, E-03, E-04, P-03, W-03, A-09, A-10, S-03, M-01.1…). Real findings are buried and repeated (W-02 ×4 on the ribs, A-01/U-04 ×3 on the shaft).

**3. Edge cases.** Build 1.1–1.8 s, analyze 2.0–5.5 s; no crashes or timeouts. See the table.

**4. Intent.** Labelled the top face Position fixed + LOCKED and a Ø6 hole Diameter fixed ±0.01 mm. Changed height 15→18 (datum moves 3 mm) and hole 6.0→6.5. Labels re-attached ("RE-ATTACHED (MOVED)", "(RESHAPED)" in small amber text), but the check returned "Ready for the shop", 0 issues, with no warning.

**5. Export / session.** No PDF, JSON, link or print view; no save or load. Reload drops everything to the landing screen.

**6. Cost.**
- UI shows only unit cost, clamps and a difference from "rev A"; no breakdown or tooltip (the API has one).
- Reacts to hole count (1 hole $4.95 → 10 holes $5.94 → 50 holes $10.34) and material (steel +$0.42).
- Raw material isn't priced. Delrin (offered in the dropdown) gives cost = null. Ø5 holes priced with a 4 mm tool. Plain block or tiny-fillet block: $0.00. Turned shaft: one −Z milling clamp, $5.96.

One AI action used: "Ask the agent to fix" returned 502 after 2.6 s; the raw OpenAI credential error was shown in green.

## Edge cases
| Part | Expected (Rafael) | Got | Verdict |
|---|---|---|---|
| 0.1 mm external fillet | Flag as pointless or ask for an edge-break chamfer; normal cost | E-01 "fillet vs chamfer_45" (4 places), size not mentioned; cost $0.00, 0 clamps | Partly correct; cost silently wrong |
| Ø3.0 blind hole, depth exactly 10×D | Pass H-04 and H-03.1 at the boundary; deep-hole advisory | Both pass; H-03.2 advisory; H-11 flat bottom | Correct |
| Pocket with 5° draft, R3 corners | Flag drafted walls | 0 cards; A-04 "is the draft required?" as a person item | Weak, borderline miss |
| Revolved stepped shaft with groove | "Lathe part / ≥2 setups"; higher cost | F-07, U-01 ("Part: absence out of range"); A-01/U-04 ×3 person items; $5.96, 1 clamp | Miss (wrong process, cost too low) |
| 0.8 mm ribs, 12 mm tall | W-01.1 passes; W-02 fails (h/t 15 > 10) | W-01.1 passes; W-02 only as 4 identical person items; P-06, F-07 cards | Miss in the card list |
| Two disjoint boxes | Error: multiple solids | "Ready for the shop", 0 issues, $5.93; T-07.2 "may be an insert" in person items | Silent wrong answer |
| Boxes touching on one edge (non-manifold) | Error: invalid solid | 0 issues, $8.18, 2 clamps | Silent wrong answer |
| 50-hole grid | Pass, scales | 0 issues, 8.6 s (analyze 5.5 s) | Correct |
| Plain block | Stock + facing cost | $0.00 | Wrong cost |
| Syntax error | Clear error | "SyntaxError: '(' was never closed" | Correct |

## Issues
**Functional bugs / wrong results**
- **Blocker: invalid geometry passes.** Multi-solid and non-manifold parts get "Ready for the shop". Fix: check solid count and validity at build time; hard error card.
- **Blocker: edits that violate a locked or toleranced label aren't flagged.** Fix: compare each re-matched fingerprint with its stored value and raise a HIGH "intent violated" card.
- **Major: stale results over new geometry.** For about 2 s after Check, the previous part's cards and face colours are drawn on the new mesh with wrong face IDs. Fix: clear results and show a spinner while analyze runs.
- **Major: $0.00 when no features are recognised**; raw material never priced. Fix: stock/material cost and a facing floor; never show $0 as a quote.
- **Major: Machinist form shows limits the check doesn't use** (min wall 1.5, min drill 1.5, drill depth 6×D vs the 0.762, 3.0, 10×D in effect). Fix: show the limits in effect and their source, or remove the fields.
- **Minor:** turned parts aren't recognised (passes as a one-clamp milled part). Ø5 holes priced with a 4 mm tool. Delrin has no cost data.

**Usability**
- **Major: no export, shareable report or session persistence.**
- **Major: rule ID and shall/should missing on designer cards**; ratios without units.
- **Major: person-judgment list mostly boilerplate.** Split missing context (ask once) from real low-confidence geometry failures; deduplicate; promote W-02-style fails to cards tagged "low confidence".
- **Minor:** "Rev A" is always the sample sensor bracket; title and max size stay the sample's.
- **Minor:** input friction (no upload/batch/shortcuts; Tab trapped; build separate from check).
- **Minor:** garbled text ("absence out of range / Yours True / Shop limit —", "As F-02.1.", "Proposed = null", "Yours —").
- **Minor:** AI error in green as raw env-var text; Check & fix badge shows the previous part's count.
- **Cosmetic:** landing footer "stub analyzer · 2 sample parts"; slow scroll-zoom when picking small holes.

## What worked well
- About 4 s per part; 50 holes in about 9 s; no crashes; clear build errors.
- Every seeded defect caught with the expected rules; boundary values (Ø3.0, 10×D) correct.
- Clear EARS rule text; issue faces highlighted on the model; identical findings merged ("4 places").
- Face/edge picking with a clear selection summary; labels re-attach and say moved/reshaped.
- Machinist view has real traceability. The API is stateless and easy to script.
