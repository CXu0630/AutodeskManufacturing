# Usability tests: combined findings

Four persona agents on Manu-Sense (`pcw-zephyr` @ 990f5ed, 2026-12-01), driving the GUI in Chrome: [Maya](report-maya.md) (designer, little CNC), [Dale](report-dale.md) (job-shop lead), [Priya](report-priya.md) (student, first part), [Rafael](report-rafael.md) (senior DFM engineer). Test parts (also a regression set: re-run them after fixes): [`test-parts/`](test-parts/).

**Round 2, with AI fixes on:** [`round2/`](round2/README.md).

**Detection is good:** every planted defect in parts 00–09 was raised somewhere, and boundary values (Ø3.0 mm, 10×D) pass correctly. The gaps are in trusting a green light, telling the user what to change, and the price.

| | Maya | Dale | Priya | Rafael |
| --- | --- | --- | --- | --- |
| Scores (1–5) | findability 4, issues 2, cost 1, labels 4, errors 2 | setup 2, flags 2, price 1, workflow 3, quoting 1 | onboarding 2, issues 2, actionable 2, errors 2, learning 3 | throughput 4, traceability 2, edge cases 2, intent 1, export 1 |

## Status after fixes

Fixed on `cxu-gui-fixes` (with GG's `gwen/stale-check-fix`), regression: `manusense-gui/click_through.py`:
- **Fixed:** round 1 #1, #2 (GUI-side whole-part cards), #4, #6, #7, #9, #10; C1, C2, C3, C6; U1, U2 (location, mm targets, ratio units), U3 (same-face cards), U4, U5, U6, U7, U8, U9 (export, reload, JSON hand-off), U10, U11, U12 (file upload, line numbers, shortcuts), U13. Round 2: A3 (GUI half), A4, A5, A7; "OK if they change…" verdict; shared profiles show their tools.
- **Open:**
  - #3/A1 locks: Quill's lock check.
  - Validator (Zephyr): #5 severity, #8 coaxial holes, A6 review, the tool-reach flag.
  - Designer (Vesper): A2, A3's agent half, A8.
  - Ours, needing rate and geometry decisions: C4 (undercuts and turned parts flagged, not priced) and C5 (tool choice).
  - Not planned: batch input, a server-side multi-user hand-off.

## Ranked issues
"Who" = how many testers hit it. Owner: GUI (Quill / Zephyr's integration), Validator (Zephyr), Cost (us).

### Wrong or misleading results
| # | Issue | Who | Owner |
| --- | --- | --- | --- |
| 1 | "Check part" checks the previous model after an unbuilt edit or failed build (can say "Ready for the shop, $0.00") | 3 | GUI |
| 2 | Invalid or implausible geometry passes as "Ready for the shop": two disjoint solids, non-manifold, a 2 m bar, a part drawn in metres (0.06 mm). No machine-size or scale check | 2 | Validator + GUI |
| 3 | Locked / toleranced labels aren't enforced: datum moved 3 mm and a ±0.01 hole grew 0.5 mm, 0 issues | 2 | GUI |
| 4 | Pasted part keeps the sample's title, max size and rev A baseline; Before/After compares against the sample | 4 | GUI |
| 5 | Severity doesn't follow shop reality: unmakeable items (closed undercut, no tool reaches, 50:1 wall) are MEDIUM or hidden; cosmetic radius items HIGH | 3 | Validator |
| 6 | Machinist form limits (min wall, min drill, drill depth) and rate are editable but unused; cards contradict them | 3 | GUI |
| 7 | Stale results drawn on the new part for ~2 s after Check (wrong face IDs) | 1 | GUI |
| 8 | Coaxial blind holes on opposite faces measured as one through hole (09: 6.667×D false alarm) | 1 | Validator |
| 9 | Confirm without a note: designer sees SHOP CONFIRMS, machinist card stays AWAITING; a note on one card shows on every card with the same rule | 2 | GUI |
| 10 | Two material sources (designer vs "checked against") | 2 | GUI |

### Cost (ours)
| # | Issue | Who |
| --- | --- | --- |
| C1 | $0.00 when no feature is recognised (plain block, fillet-only, metre-scale part); raw material never priced | 4 |
| C2 | Absolute price far too low for a one-off ($6–14 vs a shop's ~$60–250): no programming, deburr, stock material; quantity ignored (Qty 1/10/100 same) | 2 |
| C3 | Steel ≈ aluminium (+$0.08–0.42); stainless and Delrin offered in the GUI but unpriced | 3 |
| C4 | Undercut / special tooling / turned parts not priced (T-slot $5.94, shaft $5.96 as one milled clamp) | 3 |
| C5 | Tool choices implausible: Ø32 in a pocket with R3 corners, Ø20 through an 8 mm neck, Ø4 drill for Ø5–6 holes; cost tool differs from the validator's tool | 2 |
| C6 | No cost breakdown for the designer (the API has one); lead time 5 days is a placeholder shown as real | 4 |

C1 (no more $0.00: a one-setup floor) and flagging C4 (undercuts and turned parts listed as not priced) are done in the cost model (ca6ab76: `not_priced`, `excludes`; the GUI still has to show them). Most of C1–C3 follow from pricing with FabriCAD's convention and rates (per piece, handling-dominated, German rates, no material). C4–C5 come from the rule estimator's largest-tool-that-fits and one-direction-per-feature model.

### Understanding and actionability
| # | Issue | Who |
| --- | --- | --- |
| U1 | No overall verdict ("can't be made as drawn: N blocking" / "makeable, N tips") unless 0 issues | 2 |
| U2 | Cards don't say what to change: unitless ratios read as mm (Priya set R = 1.3 for "≥ 1.3"); no feature name or code line; tool size behind ratios never shown | 4 |
| U3 | One physical problem split into 2–3 cards with identical titles (H-06.1+W-01.1; F-02.2+F-03+F-04; A-03+H-07.1+U-01) | 4 |
| U4 | Template and identifier leaks: "Part: absence out of range / Yours True", "conical_standard_drill_point", "As F-02.1.", "Proposed = null", "Yours —", "YOU CONFIRMS" | 4 |
| U5 | "Needs a person's judgment" list is ~10 boilerplate lines per part, developer text ("set context.blank.type", "no recognizer"); real findings (W-02, P-07.3) buried there and never shown to the machinist | 4 |
| U6 | Rule ID / shall-should / source only on the machinist screen; designer cards lack traceability | 2 |
| U7 | AI failure (no key) shown in green as a raw SDK error; buttons stay enabled | 4 |
| U8 | No help, glossary or tooltips; jargon list in Priya's report | 1 |
| U9 | No export / shareable report; reload loses all work; designer and machinist share one browser (no hand-off) | 4 |
| U10 | Single face selection only (a label for 4 holes covers 1); selection keeps an index that points at a different face after rebuild | 2 |
| U11 | Deleting a needed feature is rewarded ("Ready for the shop", cheaper) with no "features removed" warning | 1 |
| U12 | Input friction: no file upload, batch or shortcuts; narrow editor; SyntaxError / OCC errors without line numbers | 3 |
| U13 | "stub analyzer" footer; "AI cost" reads as a part estimate | 4 |

## What worked
Fast (about 4 s per part; 50 holes in 9 s; no crashes with three testers at once). Card ↔ face highlighting. Plain "why" sentence on each designer card. Labels re-attach after rebuilds. Clear "Ready for the shop" on the clean part. Clear missing-`part` and syntax messages. Machinist notes and verdicts reach the designer on the right card. Profile and 5-axis changes flow into the checks.
