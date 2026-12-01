# Usability test round 2 (AI on): "Dale, job-shop lead, 25 years CNC"

App line (pcw-zephyr @ 990f5ed, 2026-12-01, AI on gpt-5).

## Summary

"The AI 'fixed' my deep slot by filling in 39 of its 45 mm, then told me the part was ready for the shop. That isn't a fix, it's a different part. On the T-slot the checker did find the undercut, but it put it last, at Medium, under three corner-radius flags, and the review agent ran for eleven minutes and gave up."

| Dimension | Score (1-5) |
| --- | --- |
| Shop sense of AI fixes | 1 |
| Flag accuracy | 2 |
| Price believability | 1 |
| Confirm/override workflow | 3 |
| Trust in AI changes | 1 |

AI actions used: 2 of 2 (fix-all on part 1, validator review on part 2). Parts used: 2 of 3.

## Task by task

**Landing and setup.** The role choice is clear and talks like a shop ("Teach the tool your machines and cutters once").
![Landing](01_landing.jpg)
I pasted the deep-slot part (40 x 60 x 50 block, 8 mm slot 45 mm deep) and clicked Build model. The header still says "Sensor bracket · rev A" for my own part, and the intent panel keeps the sample's "Max size 80 x 50 x 20 mm" even though my block is 40 x 60 x 50.
![Pasted code](02_pasted_code.jpg) ![Built](03_built.jpg)

**Part 1, check.** Four flags came back, all **Medium** with 0 high: depth/corner radius 22.5 (limit 4), depth/tool diameter 15 (limit 2), depth/width 5.625 (limit 4), and "width profile straight, want wider_at_top". No flag says what I'd say first: **no cutter in this shop reaches 45 mm down an 8 mm slot**. The shop tool library has Ø3 x 12 reach, Ø6 x 24 reach and Ø10 x 35 reach (11), so nothing that fits the slot gets past 24 mm. That is a "can't make it" call, not a Medium "slows feed rates". Unit cost was **$6.00** for an aluminium block 50 mm tall with a 45 mm deep slot, and the before/after table compares it with the *sample* bracket's rev A ($11.25, "−$5.25"), not with anything of mine.
![Check results](04_check_results.jpg)
"13 items need a person's judgment" expands to rule codes and phrases like "no recognizer for cavity_for_square_mating_part". I can't use that.
![Judgment items](05_judgment_items.jpg)

**Part 1, AI fix-all (AI action #1).**
![Before fix-all](06_before_fix_all.jpg) ![Running](07_fix_all_running.jpg)
After about 90 s it came back with "Ready for the shop · 0 open", $0.08, and it had already changed the code (details under AI fixes). The slot is now **6 mm deep instead of 45**.
![Fix-all result](08_fix_all_result.jpg)
The code panel cuts off long lines, so I couldn't see the change there. The change is described only in the green summary text.
![Code panel after fix](10_code_after_fix_scrolled.jpg)
![Judgment after fix](09_after_fix_judgment.jpg)

**Part 1, Machinist view.** I switched roles to flag the lost depth. There was nothing to flag: "0 awaiting you · Nothing to review · This part passes every check". A machinist can't raise a new flag. I can only answer the ones the checker made, so I had no way to say "you've changed the function of the part". Cycle time is 8.4 min (it was 8.5 min before the fix, a 39 mm cut removed for 0.1 min). It also reads "milling + drilling" on a part with no holes, and lists "Tools Ø8", which isn't in my library.
![Machinist after fix](11_machinist_after_fix.jpg)

**Part 2, closed T-slot, check.** 80 x 50 x 30 block, 8 mm neck over a 20 mm wide hidden groove, closed at both ends.
![Pasted](12_tslot_pasted.jpg) ![Built](13_tslot_built.jpg)
The checker shows 4 flags: **two HIGH** for "internal vertical corner radius 0 mm (10 places)", a Medium corner-ratio flag, and **last, at Medium, "Part: absence out of range · Yours True · Shop limit —"**, which is the undercut. The real problem is there but ranked lowest, and the title tells me nothing. A T-slot cutter physically can't get into a closed slot, so this one should be first and HIGH.
![Check](14_tslot_check.jpg) ![Undercut card](15_tslot_undercut_card.jpg)
The plain "nothing can reach these faces" result exists, but only inside "34 items need a person's judgment", as 22 duplicated lines of "U-04/A-01: low-confidence geometry; script says fail. no usable tool access direction (spindle_axis_per_setup; feature directions [])".
![Judgment items](20_tslot_judgment_items.jpg)
Clicking ISS-001 doesn't show me anything. The faces are inside the part and the viewer gives no section or x-ray view.
![ISS-001 faces](21_tslot_iss001_faces.jpg)
Unit cost $5.94 and "Tools Ø20" (machinist view): a Ø20 cutter can't pass through an 8 mm opening, and the price has no T-slot cutter or special setup in it.

**Part 2, validator review (AI action #2).**
![Before review](16_before_review.jpg) ![Running](17_review_running.jpg)
After about **640 s (≈11 min)** it ended with **"Validator review failed: no accepted review within 30 turns"**, shown in green text like a success. The flag list didn't change, and no cost or token use was shown (AI COST "— none yet"), though the run must have cost something. Under the budget rule I didn't retry.
![Still reviewing at 500 s](18_review_result.jpg) ![Review failed](19_review_failed.jpg)

**Part 2, Machinist verdict and note.** On ISS-004 (undercut) I clicked CONFIRM THE FLAG and wrote: "Confirmed. Closed T-slot: the T-slot cutter has no way in. Run one end of the slot out the side of the block, or add a 22 mm clearance hole at one end so the cutter can drop in. Also, I don't have a 20 mm T-slot cutter with an 8 mm neck in the library." After Send, my note shows on the card, but the card still reads "AWAITING YOU" and the header still says "4 awaiting you".
![Machinist T-slot](22_machinist_tslot.jpg) ![Verdict + note](23_machinist_verdict_note.jpg) ![After send](24_machinist_sent.jpg)
On the designer side the card correctly shows "SHOP CONFIRMS" with my note.
![Designer sees verdict](25_designer_sees_verdict.jpg)

## AI fixes

### AI action #1: Fix all with the designer agent (part 1, deep narrow slot)
- **Asked:** fix all 4 open flags, with no intent labels (so "every fix is allowed").
- **Wall time:** about 93 s.
- **Cost shown:** "GPT-5 · 6 calls · 84.7k in · 6.3k out · $0.08 to generate"; top bar "AI $0.08 · 1 run · 91k tok" (08).
- **Code change** (from the code panel's text; the app shows no diff):
  ```
  - slot = cq.Workplane("XY").rect(8, 40).extrude(45).edges("|Z").fillet(2).translate((0, 0, 25 - 45))
  + slot = cq.Workplane("XY").rect(8, 40).extrude(6).edges("|Z").fillet(2).translate((0, 0, 25 - 6))
  ```
  The docstring above it still says "8 mm wide slot pocket 45 mm deep", so the code now describes a part it isn't.
- **Agent's reasoning:** "Reduced slot pocket depth from 45 mm to 6 mm … Trade-off: Chose shallower pocket over widening the slot or increasing corner radii to minimize cycle time and keep part strength; aligns with Cost and Lead time priorities."
- **Fixed the flags?** Yes, on paper: 0 open, "Ready for the shop".
- **Changed anything not asked for?** It changed the part's function. 85% of the slot depth is gone, and nothing asked the designer whether 6 mm still does the job. It was applied straight to the model with no accept/reject step and no undo button in view.
- **Shop sense:** No. If this came to my bench I'd ask the designer *why* it's 45 deep before touching depth. The things I'd offer: open the slot through the bottom (it's 45 of 50 mm, so make it a through-slot and cut it from both sides, or wire/broach it); widen it to 12-16 mm with bigger corner radii so a Ø10-12 long-reach cutter fits; or split the block. Cutting the depth to 6 mm only makes sense if the depth was a mistake to begin with, and the agent never asked. With no labels, the app treated "every fix is allowed" as permission to change what the part is for.

### AI action #2: Review with the validator agent (part 2, closed T-slot)
- **Asked:** a second opinion on the 4 flags.
- **Wall time:** about 640 s, then failure.
- **Cost shown:** none. AI COST stayed "— none yet" and the top bar showed no AI meter (19).
- **Result:** "Validator review failed: no accepted review within 30 turns" (19). No ranking or explanation came back, so I can't say whether it would have ranked the undercut first. The page I was left with still ranks it last.
- **Code changed:** none (it's a review).
- **Shop sense:** N/A. Eleven minutes and an unknown spend for nothing.

## Issues

| Severity | Issue | Evidence | Suggested fix |
| --- | --- | --- | --- |
| Blocker | Fix-all made the slot 6 mm deep instead of 45 (a function change), applied it straight away, and declared "Ready for the shop". No accept/reject or undo. | 08, 10 | Make the agent propose, not apply. Show a diff and an Accept/Reject choice. Treat large dimension changes (e.g. >25% of a feature) as needing designer confirmation even when nothing is locked. Prefer fixes that keep the feature (through-slot, wider plus larger radii, split) and list the alternatives. |
| Blocker | Validator review ran about 11 min and failed ("no accepted review within 30 turns"). The failure text is green like a success, and no cost is reported. | 18, 19 | Time-box it to about 3-5 min, show the error in red with a retry option, and report tokens/$ for failed runs too. |
| Major | No "tool can't reach" flag on a 45 mm deep 8 mm slot, although the shop library's longest cutter that fits has 24 mm reach. Everything shows as Medium "slows feed rates". | 04, 11 (tool library) | Check feature depth against reach of the tools that fit (from the shop profile) and raise HIGH "can't machine with this shop's tools". |
| Major | The closed T-slot (undercut) is ranked last at Medium, titled "Part: absence out of range · Yours True · Shop limit —". The actual "no tool access" finding is buried as 22 duplicate jargon lines in "needs a person's judgment". | 14, 15, 20 | Promote U-01/U-04/A-01 tool-access failures to HIGH at the top, titled plainly, e.g. "Closed T-slot: no way for the cutter to get in". Dedupe the judgment list. |
| Major | Machinist can't raise a new flag or leave a part-level note. After the AI fix there was nothing to respond to. | 11 | Add "Raise a flag" / general note in the Machinist view. |
| Major | Prices don't make sense: $6.00 for the 45 mm deep slot, and $5.93 after removing 39 mm of depth (cycle time 8.5 → 8.4 min). $5.94 and "Tools Ø20" for the T-slot, though a Ø20 cutter can't fit the 8 mm neck. | 04, 08, 11, 24 | Feed depth/reach and undercut tooling into the cost model. Mark "can't price" when the geometry is hidden or out of reach. |
| Major | Before/after compares my pasted part with the sample "Sensor bracket rev A" ($11.25), so "−$5.25" and "Open issues 3 → 4" are meaningless. | 04, 08 | Use the first build of the pasted code as rev A. |
| Minor | A pasted part is still titled "Sensor bracket · rev A", and intent keeps the sample's max size 80 x 50 x 20 even though the part is larger. | 03, 04, 14 | Reset the name/intent when code is pasted, or ask for them. |
| Minor | Machinist card stays "AWAITING YOU" and the count stays "4 awaiting you" after Confirm + Send. The designer side shows "SHOP CONFIRMS". | 24, 25 | Update the machinist card status and counter on send. |
| Minor | No diff for AI changes. The code panel cuts off long lines, and the docstring still says 45 mm. | 10 | Show a highlighted diff; have the agent update comments too. |
| Minor | Machinist header says "milling + drilling" on parts with no holes, and the tool shown (Ø8, Ø20) isn't in the shop library. | 11, 24 | Derive operations and tools from the recognised features and the shop tool library. |
| Cosmetic | The ISSUES tile renders "40 high" / "42 high" (count and "0 high" run together). | 04, 14 | Add a separator, e.g. "4 · 0 high". |
| Cosmetic | Face highlighting for hidden T-slot faces isn't visible. | 21 | Add a section or x-ray toggle in the viewer. |

## What worked well
- Role picker and machinist panel speak a shop's language: tool library with diameter and reach, min wall, rate.
- Each flag shows Yours vs Shop limit, which is quick to scan.
- The fix-all came back in about 90 s with a clear $ / token line and a written trade-off. The explanation was honest, even though the decision was wrong.
- The machinist Confirm + note reaches the designer's card ("SHOP CONFIRMS" plus the note text), which is the right loop.
- The checker did detect the undercut and the lack of tool access. It just ranked and worded them badly.
