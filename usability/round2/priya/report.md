# Usability test round 2 (AI on): "Priya, 2nd-year ME student, first machined part"
App line (pcw-zephyr @ 990f5ed, 2026-12-01, AI on gpt-5).

## Summary
"The AI fixed my pocket and gave me a number I could check (5 ÷ 2 = 2.5, which is at most 4), but it also moved my pocket 15 mm without saying so, and it never told me *why* there was a thin wall in the first place: my own code bug. 'Fix all' fixed one thing out of six and then gave me a wall of codes like `F-02.2@internal_vertical_corner@-23,-23,4`."

| Area | Score (1–5) |
| --- | --- |
| Onboarding | 4 |
| Understandability of issues | 2 |
| AI fix as a learning aid | 3 |
| Actionability | 3 |
| Trust in AI changes | 2 |

## Task by task

**Landing and entry.** The role choice is clear, and "Enter as designer" got me to an editor with a sample part loaded. ![landing](01_landing.jpg)

**My plate.** I pasted my 60×40×8 plate: four Ø3 corner holes 4 mm in, a Ø1 hole at (15, 0), and a 20×10×5 sharp-cornered pocket that I meant to sit at (−8, 0). The Build button said "Build model", and after building it went grey with "Model is up to date". That's a nice clear signal. ![pasted](02_pasted_code.jpg) ![built](03_built.jpg)
Even after the build, the model header still said **"Sensor bracket · rev A"** (the sample) above my plate, and it kept saying that for the whole session.

**Check.** I got 5 cards: 2 HIGH and 3 MEDIUM. ISS-001 and ISS-002 are both titled "Internal vertical corner: corner radius too small (4 places)", once with a limit of "> 0 mm" and once with ">= 0.381 mm". To me that looks like the same problem listed twice. ISS-003 ("corner radius / nearest standard tool radius … Yours 0, Shop limit >= 1.3") and ISS-004 ("pocket depth / corner radius too large … **Yours —**, Shop limit <= 4") lost me. A dash for my value, and ratios with no units, didn't tell me what to change. ISS-005 (hole Ø1 < 3 mm) was perfectly clear. ![check](04_check_results.jpg)
"12 items need a person's judgment → Show" opens a list of internal notes such as "H-01: no standard_drill_sizes catalog in the shop profile (set shop_profile.tools.drills_mm)" and "A-09: blank type not given (set context.blank.type)". None of this was meant for me, and I don't know if I'm supposed to act on it. ![judgment](05_judgment_list.jpg)
The Before/After panel compares my plate with the **sensor bracket sample** ("Rev A $11.25, 3 open issues"), not with my first check. ![check](04_check_results.jpg)

**Hand fix (ISS-005).** Following the card's words I went back to step 1, changed `.hole(1)` to `.hole(3)`, rebuilt and re-checked. ![edit](06_handfix_edited.jpg) The hole card went away, but a **new HIGH card appeared**: "Hole: material to wall too small. Yours 0.5 mm, limit ≥ 0.762 mm". The card doesn't say which hole or which wall. ![after hand fix](07_after_handfix_check.jpg)
Afterwards I checked the geometry in CadQuery. My pocket was really at x = −3…17, not centred at −8, and the "middle" hole was inside the pocket floor. In CadQuery, `.center(15,0)` carries over to the next `.faces(">Z").workplane()`, so my `.center(-8,0)` was relative to x = 15. The checker was right that the wall was 0.5 mm (17 − 16.5), but nothing in the app helped me find my real mistake. The 3D view in 04 does show the pocket off to the right and no separate middle hole, but I didn't notice it.

**AI action #1, on the card I didn't understand.** I picked "pocket depth / corner radius too large" (ISS-005 after the renumbering, "Yours —"). The button relabels itself to "Ask the agent to fix · ISS-005", which is good. ![before AI](08_card_selected_before_ai.jpg) While it ran, a status line said "The designer agent is working on a change (it inspects the part and re-checks candidates; a few minutes)…" and the model showed "Building part…". ![working](09_ai_working.jpg)
After about 4.6 min the result was **0 open, "Ready for the shop"**. ![result](10_ai_result.jpg) Details are under AI fixes.

**Demo motor mount (rev A).** I pasted the file, built it, and checked it: 6 cards (1 HIGH, a 0.5 mm wall on the 4 corner bolt holes, plus 5 MEDIUM). The header again said "Sensor bracket · rev A" while showing 100 × 70 × 16 mm. ![demo check](22_demo_check.jpg)
**AI action #2: "Fix all with the designer agent"** (details below). It left 5 open. ![fixall result](24_fixall_result.jpg) ![code after](25_demo_code_after.jpg)

**Finishing the demo by hand (no AI).** Using the card limits, I set `POCKET_CORNER_R = 2.0` (8 / 2 = 4, which meets "≤ 4") and `SENSOR_D = 4.0` (16 / 4 = 4). ![hand pasted](26_demo_handfix_pasted.jpg) Five cards cleared, but a **new** card appeared: "Pocket: feature depth / tool diameter too large, Yours 2.667, limit <= 2". Fixing one rule surfaced another, and nothing had warned me. ![hand check](28_demo_handfix_check.jpg)
The Intent panel shows "Max size: 80 × 50 × 20 mm", left over from the sample, for a 100 × 70 mm part. Nothing flagged that.

**Machinist view.** The remaining flag shows raw text: "F-07 should, cost: feature depth / tool diameter 2.667 vs <= 2 , margin -0.666667", "Faces 8, 9, 10, …", "**Proposed = null**". The part is still called "Sensor bracket · rev A". ![machinist](29_machinist_view.jpg)

## AI fixes

**#1 "Ask the agent to fix · ISS-005" (pocket depth / corner radius) on my plate**
- Wall time: about 278 s. Cost shown: "$0.30 · 694.2k in · 18.7k out", "GPT-5 · 26 calls". The top bar shows "AI $0.30 · 1 run · 712.9k tok". ![result](10_ai_result.jpg) This was above the expected ~$0.20.
- Code change (from step 1 after the run): ![code](13_code_after_ai.jpg)
  ```diff
  - plate = plate.faces(">Z").workplane().center(-8, 0).rect(20, 10).cutBlind(-5)
  + sk = cq.Sketch().rect(20, 10).vertices().fillet(2)
  + plate = plate.faces(">Z").workplane().transformed(offset=(-23, 0, 0)).placeSketch(sk).cutBlind(-5)
  ```
- Did it fix the issue? Yes, and all four corner cards plus the 0.5 mm wall card cleared too: 0 open.
- Unrequested change: **it moved the pocket 15 mm**, from x = −3…17 to x = −18…2. The offset of −23 from the carried-over origin of 15 puts it at −8. That happens to match what I meant, and it is what cleared the thin-wall flag. But the explanation only says "placing it at X=-8, Y=0". It never says the pocket used to be elsewhere, or that my `.center()` chaining was the bug. I only found out by comparing the 3D views (07 vs 10) and checking in CadQuery. The app shows no diff and has no accept/undo step: the change was applied straight away.
- Did I learn why? Partly. "pocket_depth / corner_radius = 5 / 2 = 2.5 ≤ 4" finally explained what the "Yours —" card meant. "Chose R2 mm (4 mm end mill) rather than the smaller feasible R1.25–R1.5 … larger tools remove material faster" taught me that corner radius = tool radius. Good. It didn't teach me about the moved pocket.

**#2 "Fix all with the designer agent" on the demo motor mount**
- Wall time: about 109 s. Cost shown: "$0.12 · 162.9k in · 8.1k out", "GPT-5 · 8 calls". ![result](24_fixall_result.jpg)
- Code change: ![code](25_demo_code_after.jpg)
  ```diff
  - BOLT_EDGE = 3.25                  # bolt centre to plate edge
  + BOLT_EDGE = 4.0                   # bolt centre to plate edge
  ```
- Did it fix the issues? Only the HIGH one: "Addressed 1 flag". 6 open went to 5 open. It left the pocket corner radius (0.5) and the Ø2 sensor hole, citing "preserve fit" and "minor cost rule". The README fix (rev B) is BOLT_EDGE 8, POCKET_CORNER_R 4, SENSOR_D 4. I'd have changed all three, as I did by hand afterwards.
- Unexpected: the button says "Fix **all**" but it fixed 1 of 6. The text starts "Model has no exposed parameters", yet the file has a block of named parameters at the top, and it edited one of them. The "Left alone" list repeats internal IDs 13 times (`F-02.2@internal_vertical_corner@-23,-23,4: … Same as above.` × 4, and the same for F-03 and F-04). Nothing else changed.
- Did I learn why? Somewhat. "4.0 (not the minimal 3.52 mm) to give +0.49 mm margin" is useful. The reason for keeping R0.5 ("could affect mating motor or require dog-bones") used jargon I don't know (dog-bones), and the README's rev B shows R4 is fine.

## Issues

| Severity | Issue | Evidence | Suggested fix |
| --- | --- | --- | --- |
| Major | AI fix #1 moved the pocket 15 mm and didn't say so. There's no diff and no accept/undo: changes apply straight away. | 07_after_handfix_check.png vs 10_ai_result.png, 13_code_after_ai.png | Show a code diff and a before/after overlay of moved geometry. Require Apply / Undo. Have the agent list every geometric change. |
| Major | "Fix all" fixed 1 of 6 issues. The result is a wall of internal IDs (`F-04@internal_vertical_corner@23,23,4`) repeated per corner. | 24_fixall_result.png | Rename the button (e.g. "Fix what's safe"), or make it attempt all. Group "left alone" items by card title in plain words. |
| Major | The Before/After baseline and the part name stay "Sensor bracket · rev A" for pasted code. Comparisons are against the wrong part ("Open issues 3 → 5 +2"). | 04_check_results.png, 22_demo_check.png, 29_machinist_view.png | Make the first check of pasted code the baseline, and name it "Your part" or let the user name it. |
| Major | A hand fix created a new HIGH "material to wall too small" card that doesn't say which hole or wall, so the real cause (the pocket in the wrong place) stays hidden. | 07_after_handfix_check.png | Highlight the faces when a card is clicked (and say so). Name the two features in the card ("hole at (15,0) ↔ pocket wall"). |
| Major | Ratio cards are unreadable for a novice: "Yours —", "Yours 0 / limit ≥ 1.3", no units, no "change X to Y". | 04_check_results.png | Show the inputs (depth 5 mm, radius 0 mm), say what to change ("radius ≥ 1.25 mm"), and never show "—" as the value. |
| Minor | Duplicate HIGH cards for the same corners (> 0 mm and ≥ 0.381 mm). | 04_check_results.png | Merge cards for the same feature and keep the strictest limit. |
| Minor | Fixes uncover new rules (R2 corners → "feature depth / tool diameter 2.667 > 2"). The card limits don't warn about it. | 28_demo_handfix_check.png | Show the related rules on each card ("also keep depth ≤ 2 × tool Ø"). |
| Minor | The "12 items need a person's judgment" list is in developer language (`set shop_profile.tools.drills_mm`). | 05_judgment_list.png | Hide shop-config items from designers, or rephrase them as questions to the designer. |
| Minor | The intent's Max size (80 × 50 × 20, from the sample) isn't flagged for a 100 × 70 × 16 part. | 22_demo_check.png | Reset intent on new code, or flag the overrun. |
| Minor | AI #1 cost $0.30, more than the ~$0.20 expected. No estimate is shown before clicking. | 08_card_selected_before_ai.png, 10_ai_result.png | Show "about $0.20–0.30, 3–5 min" on the button or in a confirm step. |
| Cosmetic | The machinist flag shows raw "Proposed = null", "margin -0.666667", "Faces 8, 9, 10…". | 29_machinist_view.png | Format it, or hide empty fields. |
| Cosmetic | The code panel cuts lines off on the right (no wrap or visible scroll). | 10_ai_result.png, 13_code_after_ai.png | Wrap long lines or widen the panel. |

## What worked well
- Clear Build state: "Build model" turns into a greyed "Model is up to date".
- Selecting a card relabels the AI button ("Ask the agent to fix · ISS-005"), so I knew what I was asking for.
- A visible "working…" message with a time estimate, and AI cost/tokens shown on the card and in the top bar.
- AI #1's explanation does the arithmetic (5 / 2 = 2.5 ≤ 4) and explains the trade-off (R2 for a 4 mm end mill rather than the minimum). That's the most educational text in the app.
- AI #2 kept to one parameter, explained its margin (+0.49 mm), and listed what it didn't touch.
- Plain-language reasons on most cards ("Material is removed with a round rotating tool, so a radius is always left").
- The Ø1 → Ø3 hole card was immediately actionable.
