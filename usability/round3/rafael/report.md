# Usability test round 3: "Rafael", senior DFM engineer
App line: cxu-gui-fixes @ 2f7eac3, 2026-12-01 (AI on, GPT-5, my own OpenAI key).

## Summary
"Most of what I complained about is fixed. Whole-part problems are caught, rule IDs are on the cards, I get a diff with an Undo, and there is an export. But my labels still aren't enforced. I broke a ±0.01 dowel hole and a locked datum by hand, and the app said nothing, while the label form tags both properties 'enforced'. The AI fix also left R0.8 corners on a shop whose smallest cutter is Ø3, and the app still calls that part makeable."

| Area | Round 3 (1–5) | Round 2 |
| --- | --- | --- |
| Traceability of AI changes | 4 | 2 |
| Intent enforcement | 2 | 3 |
| Correctness | 3 | 4 |
| Review usefulness | 2 | 2 |
| Reporting / export | 3 | 1 |

Intent and correctness score lower than in round 2 because this round tested them harder: a hand edit against the labels, and a fix checked against the shop's tool library. They score lower because of what these tests found, not because the app got worse.

## Task by task

### 1. Edge cases, throughput, prices
I wrote eight parts and ran each one through the UI: paste, then Check part. Times are from the click to the final card state.

| Part | Time | Cards | Price each (qty 10) | My verdict |
| --- | --- | --- | --- | --- |
| Two disjoint boxes | 3.2 s | HIGH PART-01 "2 separate solids" | $15.56 | Correct (round 1 said "Ready") |
| Boxes touching on one edge | 3.1 s | HIGH PART-01 "2 separate solids" + HIGH PART-02 "invalid solid (1 edge shared by more than two faces)" | $18.10 | Correct. The two cards describe one problem, but that is acceptable |
| 80×60×15 plate written in metres | 1.9 s | HIGH PART-03 "only 0.08 mm across … scale it by 1000" + HIGH W-01.1 wall 0.015 mm | $13.64 (minimum) | Correct catch. The W-01.1 card is noise, and the part still gets a price |
| 2000 mm bar | 2.5 s | HIGH PART-04 "bigger than the 3-axis vertical mill", 2000×40×20 vs ≤ 762×406×508 | $66.87 | Correct |
| Turned stepped shaft | 3.1 s | MEDIUM F-07 "feature depth 3 × tool diameter" at (30,0,0). Verdict: "Makeable" | $14.52, 1 clamp | Weak. The quote says "looks like a turned part … lathe operations are not priced; priced as milling", but no card says so, and the F-07 card makes no sense for a shaft |
| Plain block | 2.2 s | Ready for the shop | $13.64, "Not in this price: no machined feature recognised: price is the minimum" | Fixed ($0.00 in round 1) |
| 50-hole grid (5 × 10, Ø5) | 8.2 s | Ready | $47.87 (programming 80 min, deburring $20.88/pc) | Correct, but 80 min of programming for one hole pattern looks high (my guess: a canned cycle) |
| 0.8 × 12 mm rib | 2.2 s | MEDIUM F-07 (2.96 × tool Ø, "≤ 20 mm, tool Ø10"), MEDIUM W-02 UNCONFIRMED 15 × thickness | $16.74 | W-02 is now a card (good). W-01.1 correctly passes at 0.8 mm. F-07 doesn't add up: 2.96 × Ø10 = 29.6 mm on a 17 mm tall part. The W-02 card ends with "A whole-part problem: change it in the code by hand" although it has a location |

There were no $0.00 prices. When an item isn't priced, the quote says so in a "Not in this price" line (minimum price, lathe ops). The flagged invalid parts (two solids, metres) are still quoted as if they were valid.

![edge touch: two HIGH whole-part cards](01_edge_touch.jpg)
![metres: PART-03 catches the units, plus a noise W-01.1 card](02_metres.jpg)
![turned shaft: only F-07, lathe warning hidden in the quote](03_turned_shaft.jpg)
![rib: W-02 unconfirmed card, odd F-07 target](04_thin_rib.jpg)
![50-hole grid: Ready, $47.87](05_50_holes.jpg)

### 2. Traceability and export
**Designer cards on 02_thin_wall.** Each card now shows the rule ID with MUST or RECOMMENDED ("H-06.1 · MUST", "F-03 · RECOMMENDED"), a location in mm, and "To pass this rule" targets. Related findings are folded under "Same feature, also". The 50:1 wall shows up as "Unsupported wall … (unconfirmed) · yours 50.0 × wall thickness", folded under W-01.1. The folded lines carry no rule ID in the designer view (the machinist view adds "· W-02"). The same 0.5 mm wall appears as two MUST cards, H-06.1 (pocket to wall) and W-01.1 (wall), at different coordinates.
![thin wall designer: rule IDs, grouped findings, unconfirmed W-02 folded in](06_thin_wall_designer.jpg)

**"Can't judge" list vs shop list.** The designer sees "7 things the checker can't judge" in plain words with the rule ID in brackets. The machinist sees the same 7, plus a separate "Your shop profile is missing: … standard stock sizes (S-03)". That split is right.
![machinist: rule IDs, margins, faces, shop-missing list](07_thin_wall_machinist.jpg)

**Export as a supplier package** (02_thin_wall, then demo rev A):
- Markdown: price table, issues with measured value, limit, rule ID, (shall) and face numbers, "Also on this feature", a Design intent list, "Needs a person", and the code. That is usable.
- Missing from the Markdown for a supplier:
  - No "Where" coordinates. Face numbers mean nothing outside the app.
  - No ISS numbers.
  - The Design intent section reads "face 20: diameter_fixed (locked)", with internal enum names and no geometry (no Ø, no position).
  - It doesn't say the check was automatic only: "validator: changes_required" appears even when `reviewed` is false.
- "Needs a person" in the export is the raw list: 14 lines, including W-02 four times ("script says pass" three times and "fail" once), and jargon such as "no data field for callout sharp_edge_callout" and "(no recognizer)". The UI shows a clean 7-item list instead.
- JSON: full state (shop, brief, intents with geometric fingerprints, code, rev A code, report, verdicts, notes, `ai_changes`). It is a good hand-off file. No key was in any export (I checked).

**Settings export rev A → import onto rev B (demo).** On rev A, all 15 demo labels came in as exact matches. I exported them with "Export settings", pasted rev B, built it, and imported the file.
- Correct: motor holes and pocket floor exact, sensor hole "same place, resized", four frame bolts "MOVED 6.7 MM" and unticked by default.
- **Not trustworthy:** the bottom datum (Locked) shows "MOVED 0.1 MM" and is unticked. In rev B the bottom face is still at the same Z. Only its centre shifted because the bolt holes in it moved. Importing with the defaults drops the most important locked label on the part.
- After import, rev B shows "Ready for the shop" and 10 labels. Nothing on the check screen says that 5 labels, including the locked datum, were left behind.
- Pasting rev B starts a new rev A, so Before / After can't compare the two revisions.
- The imported shop is reported as "profile updated by the machinist", which is not who changed it.

![rev B import: bottom datum 'moved 0.1 mm', unticked](08_import_rev_b_preview.jpg)
![rev B after import: Ready, 10 labels, no word about the dropped datum](09_rev_b_check.jpg)

### 3. Intent on 05_hole_near_edge.py
I picked Face 8 (the Ø8 hole 0.4 mm from the wall) and set Diameter fixed, ± Tolerance 0.01 mm, with the note "Press fit for an 8 mm dowel pin". I picked Face 2 (top) and set Position fixed, Locked, as Datum A. In the form, both properties carry an "ENFORCED" tag with the hover text "Measured after every change", and the panel says "Fixes will respect these labels".
![two labels, 'enforced' tags](10_intent_labels.jpg)

I then edited the code by hand: `hole(8)` → `hole(8.2)` on the dowel hole (+0.2 mm against ±0.01), and `box(60, 40, 12)` → `box(60, 40, 14)` (the locked top face rises 1 mm). After Check part:
- **No card says a label was violated.** The labels only show small amber tags, "RE-ATTACHED (RESHAPED)" and "RE-ATTACHED (MOVED)". This is the same as round 1.
- What did come up, by accident: HIGH PART-05 "bigger than your max size" (the max size was taken from rev A's bounding box), and a folded MEDIUM "hole diameter out of range · yours 8.2 mm · limit — mm" (H-01, not a stocked drill). Neither one mentions my labels.
- The machinist view also shows the labels with RESHAPED / MOVED and no violation.
- The exports are worse than silent: the JSON intent now stores the hole as radius 4.1 (`match: "reshaped"`). The nominal Ø8.00 I labelled is lost, and a supplier reading it would see Ø8.2 ± 0.01.
- Unrelated leftovers on the same screen: H-05.2 gives "To pass this rule: hole area inside material ≥ 0.75 mm, or hole area ≤ 0.9 mm" (mm for an area ratio), and H-05.1 still says "Not stated", "Yours present / Shop limit none", "(should): None".

![hand edit breaks both labels: no violation card](11_intent_violated.jpg)

### 4. AI on 01_sharp_corners.py (my two paid actions)
**Before.** The cards were HIGH F-01 · MUST (R0, 4 places) and HIGH F-02.1 · MUST (R0.3 vs ≥ 0.381, 4 places), with F-03/F-04 folded in. The source line said "Automatic checks only: not reviewed … Review below to unlock the designer agent's fixes". There were no fix buttons: I counted 0 card fix buttons and no Fix all. That is correct.
![before review: no fix buttons](12_ai_before_review.jpg)

**Review with the validator agent.** A popup ("Hang tight…") can be closed, and the run keeps going. The review finished in 103 s and cost $0.10 (GPT-5, 2 calls, 26.8k in, 8.8k out).
- Afterwards the source line reads "Reviewed by the validator agent at 20:01: judgment calls settled where it could." The time has no time zone, while the export uses UTC (01:03).
- "Ask the agent to fix this" appeared on each card, plus "Fix all with the designer agent" and "Review again".
- **The cards did not change:** same two cards, same values.
- The can't-judge list went from 7 to 6 items. M-01.1 (material machinability) disappeared without a reason. In the API response the raw list went from 11 to 8 items (W-02, T-07.2 and M-01.1 dropped).
- The only summary is still the generic "judgment calls settled where the evidence allowed". I can't see what the review decided, or why.

![review running popup](13_ai_review_running.jpg)
![after review: 'Reviewed … at 20:01', fix buttons, cards unchanged, list 7→6](14_ai_after_review.jpg)

**Fix all with the designer agent.** It took 120 s and cost $0.25 (14 calls, 615.4k in, 12.7k out). The top bar shows "AI $0.35 · 2 runs · 663.6k tok".
- What it did: it rewrote the pocket as a cut with R0.8 vertical fillets, and changed the slot fillet from R0.3 to R0.8. That clears F-01 and F-02.1. Position, size and depth were kept. F-03/F-04 were left alone as a stated trade-off.
- Traceability is good now:
  - an inline red/green diff, "AI-1: the agent changed your code … Check the change before you rely on it", and "Undo this change";
  - Before / After with "Fixed since rev A";
  - an "AI-1 All open flags" entry under "Changes by the designer agent" on the machinist screen;
  - the reason text in the Markdown export, and the before and after code in the JSON.
- Gaps:
  - The Markdown export has no diff.
  - The machinist log names rules only inside the prose.
  - "Fixed since rev A" lists two items with the same title ("corner radius too small (4 places)") and no rule IDs.
- **Does it respect the review?** I can't tell. The status line says the agent "is working from the validator agent's review", but the proposal never mentions the review, and the review changed nothing visible.
- **Correctness problem:** the shop's tool library (machinist view) has Ø3, Ø6 and Ø10 flat end mills. R0.8 internal corners can't be cut with a Ø3 (R1.5) tool. Yet the result is "Makeable: 1 recommendation". The only remaining card is F-03, RECOMMENDED, "corner radius ≥ 2 mm (the shop's tool is R1.5 mm)". The quote is unchanged at $17.32 with "corners Ø3". As drawn, this shop can't make the part, and the app doesn't say so.
- After the fix the cards go back to "Automatic checks only: not reviewed", and the fix buttons disappear. Fixing the remaining F-03 would take another paid review first.

![after fix-all: diff, Undo, Before/After, F-03 left](15_ai_after_fix.jpg)
![machinist: 'Changes by the designer agent' log, tool library Ø3/Ø6/Ø10](16_ai_machinist_log.jpg)

## Issues

| Severity | Issue | Where | Evidence | Suggested fix |
| --- | --- | --- | --- | --- |
| Blocker | Labels are not enforced. A hand edit that breaks a ±0.01 diameter label and a Locked position label gives no violation card. The only signs are the amber RESHAPED / MOVED tags, while the form promises "enforced · measured after every change". | Check & fix, Machinist | 10_intent_labels.jpg, 11_intent_violated.jpg | Compare each label against its rev A fingerprint on every check. Raise a HIGH card such as "Label violated: Ø8.20 vs 8.00 ± 0.01" or "Datum A moved +1.0 mm in Z", and block "Ready". |
| Major | The export overwrites the labelled nominal with the violated geometry (radius 4.1, `match: reshaped`). | data (JSON), report (Markdown) | 11_intent_violated.jpg | Keep the original nominal and tolerance in the label, and export the measured value and pass/fail next to it. |
| Major | A corner radius below the smallest shop tool (R0.8 vs Ø3 cutter) gets only a RECOMMENDED F-03 card, and the part is "Makeable". The quote still uses Ø3. The AI fix leaves the part in this state. | Check & fix, quote | 15_ai_after_fix.jpg, 16_ai_machinist_log.jpg | Add a MUST check: internal corner radius ≥ smallest tool radius in the shop library (or flag "needs a tool the shop doesn't have"). Give that limit to the designer agent. |
| Major | Settings import marks an unmoved datum plane as "MOVED 0.1 MM" (centroid shift from changed holes) and leaves it out by default. The check screen never says labels were dropped. | Import settings, Check & fix | 08_import_rev_b_preview.jpg, 09_rev_b_check.jpg | Match planes by normal and offset, not centroid. After import, show "5 labels not carried over" on step 2. |
| Major | The review doesn't visibly change the cards, and it silently drops items (M-01.1 from the list; W-02, T-07.2 and M-01.1 from the raw list). The only summary is generic. | Check & fix | 14_ai_after_review.jpg | Show a short review log: per item, kept, settled or promoted, with the reason. |
| Major | The turned shaft is "Makeable" with one irrelevant F-07 card. The lathe warning is only in the quote. | Check & fix | 03_turned_shaft.jpg | Raise a whole-part card ("turned part: needs a lathe or 2+ setups, not priced"). |
| Minor | The Markdown export lacks Where coordinates, ISS numbers, review status and the AI diff. Its intent list uses enum names and face numbers without geometry. "Needs a person" is the raw 14-line list with W-02 four times. | report (Markdown) | (export files; see section 2) | Use the UI's wording and grouping. Add coordinates, label geometry, "automatic only / reviewed at (UTC)", and the diff. |
| Minor | F-07 targets don't add up: "2.96 × tool Ø" with "tool Ø10" on a 17 mm part (rib), and "3 × tool Ø" on a shaft. | Cards | 04_thin_rib.jpg, 03_turned_shaft.jpg | Show the depth and tool used. Don't apply F-07 to a standing rib or a revolved surface. |
| Minor | H-05.2 target in mm for an area ratio. H-05.1 still shows "Not stated", "Shop limit none" and "(should): None". | Cards, Machinist | 11_intent_violated.jpg | Fix the target text, and hide empty fields. |
| Minor | The same thin wall gives two MUST cards (H-06.1 and W-01.1). The metres part gets an extra W-01.1 card on top of PART-03. | Cards | 06_thin_wall_designer.jpg, 02_metres.jpg | Fold same-geometry findings into one card. Suppress geometry rules once PART-03 fires. |
| Minor | The W-02 card (located) ends with "A whole-part problem: change it in the code by hand". | Card | 04_thin_rib.jpg | Use the whole-part line only for PART-xx cards. |
| Minor | Flagged invalid parts (two solids, metres) still get a normal price. | Quote | 01_edge_touch.jpg, 02_metres.jpg | Show "not priced: fix the whole-part problem first". |
| Minor | Pasting rev B starts a new rev A, so Before / After can't compare two revisions. Imported shop settings show as "profile updated by the machinist". | Check & fix | 09_rev_b_check.jpg | Offer "paste as a new revision of this part". Say "imported from <file>". |
| Cosmetic | The review time "20:01" has no zone. The export uses UTC (01:03). "Fixed since rev A" lists two identical titles without rule IDs. | Check & fix | 14_ai_after_review.jpg, 15_ai_after_fix.jpg | Show the zone (or UTC everywhere). Add rule IDs to the fixed list. |

## Fixed since round 2
- **Rule IDs on designer cards:** fixed ("F-01 · MUST", "F-03 · RECOMMENDED") (06, 14).
- **AI diff not shown:** fixed. There is an inline diff with Undo (15).
- **Machinist view has no history after an AI fix:** fixed with "Changes by the designer agent" (16).
- **No export:** fixed. Markdown and JSON are both available. The Markdown needs work (see Issues).
- **Before / After against the sample:** fixed. A pasted part is its own rev A (15, and "Nothing to compare yet" on first check).
- **W-02 not promoted to a card:** fixed. It is a card, or a folded finding marked "unconfirmed" (04, 06).
- **"32 high" tile:** fixed ("2 · 0 high").
- **Fix buttons before review:** the order is enforced. There are no fix buttons until "Reviewed by the validator agent at HH:MM" (12, 14).
- **From round 1:**
  - disjoint solids now a HIGH card (01);
  - plain block priced at a stated minimum instead of $0.00 (05 shows a priced part);
  - metre-scale and oversize parts caught (02).

## Still broken from earlier rounds
- **Locked / toleranced labels not enforced** (round 1 #3, round 2 A1). Still open, and the README lists it as open (11).
- **Review drops items silently, and its summary is generic** (round 2). Still the case (14).
- **Shop limits:** "MIN WALL 1.5 mm ignored" could not be retested. The default shop's min wall is now blank (grey 0.762). The demo job shop's 1.0 mm is applied: "Shop limit >= 1 mm" on rev A.
- **Filler text:** "Not stated" and "(should): None" on H-05.1/H-05.2 are still there (11).
- **Turned parts:** not treated as turned parts. There is only a note in the quote (03).
- **Diameter and Position on one label:** still radio buttons, one property per label (10). Two labels on one face work.

## What worked well
- Whole-part checks are fast (2–3 s) and plain-spoken. "Scale it by 1000 (m)" and "Join the bodies (union)" are exactly what a designer needs.
- Cards now carry the rule ID, MUST or RECOMMENDED, a location in mm and a mm target. Grouping by feature removed most of the repetition.
- Review first, then fix, is clear. The source line on the cards tells you whether you're looking at automatic or reviewed results.
- The AI change is fully reversible and visible: diff, Undo, Before / After, machinist log, and JSON with before and after code. The fix itself was minimal and explained its trade-offs.
- The quote is honest about what it leaves out ("Not in this price…", "Not included…").
- Settings import got the moved bolt holes and the resized sensor hole right, and it is cautious by default about moved Locked labels.

AI actions used: 2 of 2.
- "Review with the validator agent" on 01_sharp_corners: 103 s, $0.10 (2 calls, 26.8k in, 8.8k out).
- "Fix all with the designer agent": 120 s, $0.25 (14 calls, 615.4k in, 12.7k out).
- Session total shown in the top bar: "AI $0.35 · 2 runs · 663.6k tok".
