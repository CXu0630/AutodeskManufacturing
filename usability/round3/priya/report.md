# Usability test round 3: "Priya", 2nd-year ME student, first machined part
cxu-gui-fixes @ 2f7eac3, 2026-12-01. Headless Chrome 1440×900, AI on (OpenAI, gpt-5).

## Summary
"This time the cards gave me numbers in millimetres, and I could fix my pocket on my own: R2 and it was gone. When the AI changed my code it showed me the exact line, red and green, with an Undo button. But it made my 1 mm pin hole 3 mm, and my pin is 1 mm. The first number I tried (R0.5) also just woke up a stricter rule that nobody had mentioned."

| Area | Round 3 (1–5) | Round 2 |
| --- | --- | --- |
| Onboarding | 4 | 4 |
| Understandability of issues | 3 | 2 |
| AI fix as a learning aid | 3 | 3 |
| Actionability | 4 | 3 |
| Trust in AI changes | 4 | 2 |

## Task by task

**1. My part.** I wrote `priya_plate.py`: a 60 × 40 × 8 plate, 4 × Ø3 holes 5 mm from the edges, a Ø1 pin hole 6 deep at (15, 0), and a sharp 20 × 12 × 6 pocket at (−8, 0). I used `pushPoints` this time, so no `.center()` chaining. "Open file…" loaded it at once. The part is named "priya_plate" (not "Sensor bracket") and the button says "Model is up to date". ![opened](01_opened.jpg)
- The hint under the editor says "The final shape must be assigned to a variable named `part`". My file uses `result = plate` and it built fine, so the hint is wrong or incomplete.
- The step 2 chip already shows a red "2" before I'd pressed Check.
- The code box still cuts my lines off on the right.

**2. First check.** A verdict banner said "Not ready for the shop: 1 must-fix, 1 recommended", with "Fix the HIGH cards first". That's clear. ![check](02_check.jpg)
- **Corner card (HIGH, F-01).** It says "Yours 0 mm, Shop limit > 0 mm, Where 4 places, e.g. (−18, −6, 1) mm", and clicking it turns the pocket walls red. Under "Same feature, also" it lists three more rules. One limit is "≥ 0.381 mm". Another is "≥ 1.3 × nearest standard tool radius". The third is "pocket depth / corner radius: yours ∞ (sharp corner), limit ≤ 4". None of the four had a "To pass this rule" box, so I didn't know which radius to pick.
- **Hole card (MEDIUM, H-03.2).** "Yours 6 × hole diameter", "Where at (15, 0, 4) mm", and a box: "To pass this rule: hole depth ≤ 4 mm, or hole diameter ≥ 1.5 mm". ![hole card](03_hole_card_target.jpg) The box right below it says "Hole: hole diameter too small … limit ≥ 3 mm". So 1.5 mm passes one rule and fails the other.
- The ISSUES tile reads "2 1 high". That's fine on screen, but the text copies as "21 high".

**3. Price, "can't judge" list, Glossary.** The price is "$19.29 each for 10, $192.87 in total". Under it is "Tools: roughing Ø10 · corners Ø3 · drills Ø1, Ø3", and the Breakdown has a table: programming, setup, machining, loading, deburring and material, plus the stock size and what's not included. Deburring ($5.57) costs more than machining ($3.17), which surprised me, but it's all readable. The CLAMPS tile says 1, but nothing calls it a "setup", the word the breakdown uses. "9 things the checker can't judge" is now plain-ish: "Can this blind hole be through? (H-08)" and "Functional depth not given (H-09)". These are real questions to me, but I can't answer them anywhere. "Corner-relief (dog-bone) recognition is unreliable (P-03)" is still jargon. ![can't-judge list](05_cant_judge.jpg)
The Glossary is good. "Nearest standard tool radius: '1.3 × tool radius' means 30 % rounder than that cutter" finally explains the ratio. ![glossary](06_glossary.jpg)

**4. Fixing by hand with the cards' numbers.**
- I made the corners R0.5 (the HIGH card said ≥ 0.381) and the pin hole 4 deep (the card said depth ≤ 4). Both HIGH cards cleared. Then a **new** MEDIUM card appeared: F-02.2, "corner radius > 0.794 mm". It had never been listed under "Same feature, also" before. Now that the radius isn't 0, the related rules show targets: "corner radius ≥ 2 mm (the shop's tool is R1.5 mm)" and "pocket depth ≤ 2 mm, or corner radius ≥ 1.5 mm". The pin-hole card switched to "diameter too small" plus "flat, should be pointed drill-tip bottom". ![after R0.5](07_fix_r05.jpg)
- I set R2 and made the pin hole go through. All corner cards cleared, so **the number was enough** for the pocket. ![after R2](08_fix_r2.jpg) Before/After lists "Fixed since rev A: Internal vertical corner…". For the pin hole, a through hole has depth 8, so H-03.2 came back ("Yours 8 ×"). The card's target is "diameter ≥ 2 mm", which still fails the ≥ 3 mm rule. For the drill-tip bottom, **the number was not enough**: the card doesn't say how to make a pointed bottom in CadQuery.
- The price stayed at $19.29 through all of this.

**5. Beginner mistakes on purpose.**
- **Syntax error** (a missing `)` on line 15): the red box says "SyntaxError: '(' was never closed (line 15). The model shown is the last successful build; fix the code before checking." and Check doesn't go ahead. Clear. ![syntax](09_syntax_error.jpg)
- **Part in metres**: the first card is HIGH PART-03, "Part: only 0.06 mm across … probably drawn in metres or inches: scale it by 1000 (m) or 25.4 (in)". The verdict is "Not ready". ![metres](10_metres.jpg) But it still shows a price ($13.64, −$5.65), and the 3D view auto-zooms so the part looks normal. It also adds 6 more cards for the tiny features (corner 0.002 mm and so on), which a beginner might try to fix one by one.
- **Two bodies** (a floating cover block): HIGH PART-01, "2 separate solids … Join the bodies (union)", plus PART-05, "bigger than your max size 60 × 40 × 17.5". ![two bodies](11_two_bodies.jpg) It also gave three false signals. "1 pocket removed since rev A" appeared, but the pocket is still there. A HIGH "corner radius too small: Yours 0 mm" came back, although the pocket has R2. And the part still got a price ($26.36, 2 clamps).
- **Deleted holes** (one mounting hole and the pin hole): a red line says "2 holes removed since rev A. A part gets easier and cheaper when features go: check the part still does its job.", above a green "Ready for the shop". ![deleted](12_deleted_holes.jpg) So deleting a needed hole is called out. But Before/After still lists "Hole: hole depth / hole diameter too large" under **Fixed** since rev A, and the price drops $1.33, so it still feels like a reward. It doesn't say which holes went.

**6. Labels on the 4 mounting holes.** I clicked one hole ("Face 7 · Cylinder · R1.5 mm · axis Z"). "Select all like this" said "Face 7 + 3 more … the label goes on all 4". I picked Position fixed / Locked / a why. Four labels were added and all four holes turned light blue. My script ran the same step twice, and the app happily added **4 identical duplicates** (8 labels, "Already on this face" twice). The "Clear selection (4)" button also overlaps the "Ghosted" button. ![duplicates](13_duplicate_labels.jpg) I deleted them all and redid it with **shift-click** on each hole. The header counted up ("+1 more", "+2 more", "+3 more"). Four labels, four light-blue holes. ![labels](14_labels_four.jpg) The labels say "Face 7 / 6 / 16 / 18", which tells me nothing about which corner is which. Below them it says "Fixes will respect these labels." (more under AI).

**7. AI action 1: Review with the validator agent.** The key dialog is clear about billing. While the review ran, a popup said "Hang tight: the validator agent is reviewing the results… This may take a few minutes. Running for 1:01. You can close this popup…". That's reassuring: I knew it was alive and how long it had been. It finished after **about 221 s**. ![review result](15_review_result.jpg) The result: the same single card, a blue line "Reviewed by the validator agent at 20:06: judgment calls settled where it could", and "GPT-5 · 3 calls · 34k in · 14.4k out · $0.16". The "can't judge" list went from 9 to 6 items, but nothing says which three it settled or what it decided. For $0.16 and almost 4 minutes, I couldn't see what I got, except that the fix buttons were now unlocked.

**8. AI action 2: "Ask the agent to fix this"** on the pin-hole card. The popup says "Hang tight: the designer agent is fixing your part… tries changes and re-checks each one". ![fix popup](16_fix_popup.jpg) Done after **about 82 s**. ![fix result](17_fix_result.jpg)
- The result is **clear**. A box titled "AI-1: the agent changed your code (ISS-001 …). Check the change before you rely on it: it can move or resize features you didn't ask about." shows a red/green diff: `- PIN_D = 1` / `+ PIN_D = 3`, with an **"Undo this change"** button. The text explains the arithmetic ("depth/diameter from 8 to 2.67 (≤ 4)") and the trade-off ("uses the same 3 mm tool as the M3 holes").
- **Did it move anything I didn't ask?** No. The mounting holes and the pocket are unchanged, and the diff has one line. But it resized the feature I asked about in a way that breaks it: my pin is Ø1, and the hole is now Ø3. It never offered "blind 4 mm deep" (the card's other option). The comment still says "small locating pin hole". I hadn't labelled that hole, so it was allowed, but it didn't ask what the hole is for.
- Afterwards it says "Ready for the shop" and "Automatic checks only: not reviewed by the validator agent yet". OK: the new version needs its own review.
- **Undo** (free) put `PIN_D = 1` back and restored the card, with the earlier review still attached ("Reviewed … at 20:06" and the fix buttons). ![after undo](18_after_undo.jpg)

## Issues

| Severity | Issue | Where | Evidence | Suggested fix |
| --- | --- | --- | --- | --- |
| Major | A sharp corner (radius 0) gets no mm target. The "To pass" boxes only show up once the radius is above 0, and the 0.794 mm rule (F-02.2) appears only after you fix to the first limit. Fixing by the number on the card (0.381) leads to a second round. | Check & fix, corner cards | 02_check.jpg, 07_fix_r05.jpg | For radius 0, give the target that clears all corner rules at once ("corner radius ≥ 2 mm: the shop's corner tool is R1.5"). List F-02.2 under "Same feature, also" from the start. |
| Major | The designer agent made a Ø1 locating-pin hole Ø3. It changed what the feature is for, without asking, and the card's other option (blind, ≤ 4 mm deep) wasn't offered. | AI fix result | 17_fix_result.jpg | Before resizing a hole, ask or show both options. Mention "this changes the fit of whatever goes in this hole". |
| Major | "Fixes will respect these labels." The README says labels only go to the agent as notes and nothing blocks a fix that moves a labelled face. | Step 1, under All labels | 14_labels_four.jpg | Say "The agent is told about these labels (not enforced yet)" until they are enforced. |
| Major | The validator review ($0.16, about 4 min) shows nothing it decided. The card is unchanged, and "can't judge" went from 9 to 6 with no word on which items or what verdict. | After review | 15_review_result.jpg | List what the review settled ("H-08: hole can be through, no action", "dismissed: …") on the cards or in a short summary. |
| Minor | A "To pass" target contradicts its sibling rule: "diameter ≥ 1.5 mm" / "≥ 2 mm" while "diameter too small" needs ≥ 3 mm. | Hole card | 03_hole_card_target.jpg, 08_fix_r2.jpg | Combine the targets of the same feature ("depth ≤ 4 mm, or diameter ≥ 3 mm clears both"). |
| Minor | Two bodies give false signals: "1 pocket removed since rev A", a HIGH "corner radius 0 mm" on an R2 pocket, and a price. | Check & fix | 11_two_bodies.jpg | Run only the whole-part checks (and no price) when PART-01 fails, or mark the rest "may be wrong until the part is one solid". |
| Minor | A part in metres still gets a price and 6 extra feature cards. The 3D view auto-zooms so it looks normal. | Check & fix | 10_metres.jpg | When PART-03 fires, hide the feature cards and the price. |
| Minor | Deleting holes is warned about, but Before/After lists the deleted hole's rule as "Fixed since rev A" and doesn't say which holes went. | Before/After | 12_deleted_holes.jpg | List "removed" apart from "fixed", and give the removed holes' positions. |
| Minor | The same label can be added twice to the same faces (8 labels on 4 holes). | Design intent | 13_duplicate_labels.jpg | Skip or merge a label that is identical to one already there. |
| Minor | No help to make a "pointed drill-tip bottom" in CadQuery. | Hole card | 07_fix_r05.jpg | Add a one-line how-to ("use `cskHole` / a cone cut, or make it through"). |
| Minor | The hint says the shape must be in a variable named `part`, but `result` works. | Step 1 | 01_opened.jpg | Say which names are accepted. |
| Cosmetic | "Clear selection (4)" overlaps the "Ghosted" button. | Step 1 viewer | 13_duplicate_labels.jpg | Wrap the toolbar or move Ghosted. |
| Cosmetic | Labels are listed as "Face 7 / 6 / 16 / 18": no position. | Labels list | 14_labels_four.jpg | Add the centre ("hole at (−25, −15)"). |
| Cosmetic | The code panel still cuts long lines off (also in the diff). | Step 1, Current code, diff | 01_opened.jpg, 17_fix_result.jpg | Wrap or scroll horizontally with a visible bar. |

## Fixed since round 2
- **The AI moved things without saying (my round 2 Major): fixed.** There's a code diff, a warning that it can move features, and Undo, which I tried and which worked. This fix moved nothing else. (17, 18)
- **Part name and baseline:** the opened part is "priya_plate", and Before/After compares with my own first check, not the sample. (01, 08)
- **Ratios read as mm:** mostly fixed. "To pass this rule: hole depth ≤ 4 mm", "corner radius ≥ 2 mm (the shop's tool is R1.5 mm)", and the Glossary explains "× tool radius". Still missing at radius 0. (03, 07, 06)
- **"Yours —":** now "∞ (sharp corner)". (02)
- **Which hole:** cards give "Where at (15, 0, 4) mm", and clicking a card colours the faces. (03, 02)
- **Duplicate corner cards:** merged into one card with "Same feature, also". (02)
- **"12 items need a person's judgment" in developer language:** now "things the checker can't judge" in plain-ish sentences. Some jargon is left (dog-bone). (05)
- **Line numbers for errors:** "(line 15)". (09)
- **2 m / tiny parts passing:** PART-03 catches metres. (10)
- **Deleting a needed feature rewarded:** now warned about, in red. (12)
- **Max size from the sample:** now my part's own 60 × 40 × 8, and PART-05 fires when exceeded. (11)
- **No time/cost estimate before AI:** the popup now shows the elapsed time and "a few minutes". Cost is shown after the run, still not before.

## Still broken from earlier rounds
- Fixing one rule can still surface a new rule that wasn't listed (round 2: depth / tool diameter; round 3: F-02.2 > 0.794 mm). (07)
- The code panel still cuts lines off. (01)
- A deleted feature still lowers the price and counts as "Fixed". (12)
- There is still no cost estimate before clicking an AI button.

## What worked well
- The verdict banner ("Not ready: 1 must-fix" / "Makeable" / "Ready for the shop") tells a beginner what matters first.
- "To pass this rule" boxes in mm. R2 fixed all corner cards in one go.
- The syntax error gives the line number and keeps the last good model.
- The whole-part checks for metres and two bodies say exactly what to do ("scale it by 1000", "Join the bodies (union)").
- "Select all like this" and shift-click both work, and the header says "the label goes on all 4". All four holes show the label colour.
- The progress popup: what's happening, elapsed time, and "you can close this, it keeps working".
- The AI result: a one-line diff, an explanation with the arithmetic, a warning to check the change, and a working Undo.
- The Glossary explains the ratios in plain words.

AI actions used (2): "Review with the validator agent", about 221 s, $0.16 (GPT-5 · 3 calls · 34k in · 14.4k out). "Ask the agent to fix this" (ISS-001), about 82 s, $0.07 (GPT-5 · 8 calls · 77.1k in · 5.5k out). The top bar showed "AI $0.23 · 2 runs · 131k tok". Undo was used once (free).
