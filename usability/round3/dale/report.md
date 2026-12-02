# Usability test round 3: "Dale", job-shop lead (25 years CNC)

cxu-gui-fixes @ 2f7eac3, 2026-12-01. AI on (GPT-5, my own key), custom shop "Dale's Precision".

## Summary

"Now it takes my shop seriously. It uses my tools, my rates and my min wall, and a one-off finally costs more than a batch. The quote even says out loud what it can't price. But the flags still say 'the shop can make it as drawn' right above a red line saying no tool of mine reaches. And the AI 'fixed' my deep slot by tapering it the wrong way: the top opening is now 3.3 mm and it opens out to 8 mm at the bottom. That's a dovetail, not draft, and the app cut the price by $7 for it."

| Area | Round 3 | Round 2 |
| --- | --- | --- |
| Shop sense of AI fixes | 1 | 1 |
| Flag accuracy | 2 | 2 |
| Price believability | 3 | 1 |
| Confirm/override workflow | 4 | 3 |
| Trust in AI changes | 2 | 1 |

Shop setup (scored in round 1 only): 4 now, 2 in round 1.

## Task by task

**1. My shop (Machinist, Custom).** I entered Dale's Precision / Haas VF-2, min wall 1.0, min drill 1.5, max drill depth 8×D, end mills Ø3×12, Ø6×24, Ø10×35 and Ø12×40 (added with "+ Add tool"), drills 2.5–10.2, $95/h machine, $65/h labour, and stock $/kg. Save says "Saved. The part is re-checked and re-priced against it now." It did: on the sample bracket the price went from $20.72 to $21.91 and roughing went from Ø10 to my new Ø12. My min wall shows up as "Shop limit >= 1 mm" on cards. Round 1's "shop fields ignored" is fixed.
One oddity: right after I set min wall 1.0, the bracket got a new W-01.3 card that reads "wall thickness 1 vs > — mm, margin 0" for a 1 mm wall. The limit shows as a dash, and the wall sits exactly at my limit, so it shouldn't fail.
![My shop saved and re-priced](01_my_shop_saved.jpg)

**Shared profile.** Picking `shops/cmu-techspark.yaml` now shows its machine, end mills as Ø×reach (Ø6×16 … Ø25×52), drill list and "Limits: the ruleset's own". That's fixed since round 1. After Save the part was re-priced at $20.14 with "roughing Ø25 · corners Ø6". The pocket has R0.5 corners, and the smallest TechSpark end mill is Ø6, so it can't make R0.5 at all. The card still says Medium "Makeable … The shop can make it as drawn".
Switching back to Custom kept my tools and rates, but the Machine field now said "techspark-haas-mini-mill" (my "Haas VF-2" was overwritten). For a moment the Shop name read "cmu-techspark" too, until I retyped it. From then on every check said "Checked against Dale's Precision · techspark-haas-mini-mill".
![TechSpark profile, Ø6 corners on R0.5](02_techspark_profile.jpg)

**2a. 03 deep narrow pocket (8 mm slot, 45 deep).** The quote finally says what I'd say: "Not in this price: no end mill in the shop reaches 45 mm deep through 8 mm … (longest that fits: Ø6 × 24 mm): long-reach tooling or EDM, not priced", in red. The flags don't agree with it. The banner says "Makeable: 2 recommendations. The shop can make it as drawn", and all the cards are Medium (F-04, F-07, P-01.2, P-02). A slot no tool of mine reaches is a can't-make, not a recommendation. One "To pass" target asks for "corner radius ≥ 11.25 mm" in an 8 mm wide slot, which is impossible.
Price: $66.68 for one, $21.82 each for 10. The Breakdown lists Programming 31 min and Setup 15 min, both per job, plus machining 5.4 min, loading, deburring and material. Without the long-reach work that's fair cost for a straight-in pocket, and the Not-included list (special tooling, inspection, finishing, margin) is honest. My real quote would be $250+ one-off, because I'd sub it to EDM or buy a long-reach cutter. The app tells you that part isn't in the price.
![Deep slot, qty 1, quote breakdown](03_deep_slot_qty1.jpg)
![Deep slot on the machinist screen](04_deep_slot_machinist.jpg)

**2b. 08 closed T-slot.** The undercut card is now titled plainly "Undercut found", but it's still Medium/recommended, it comes second, and it shows "Faces —". At the top is a HIGH F-01 "internal vertical corner radius 0 mm (10 places)". The neck and groove both have filleted ends (R3.9 and R5), so my guess is those zero-radius corners are the horizontal steps a T-slot cutter leaves anyway. That makes it a false HIGH in front of the real killer. The quote does say "undercut … 4270 mm3 no straight tool path reaches (T-slot, dovetail or groove cutter, or a second operation); priced as straight-in". That's honest, but $14.52 each for 10 with 0.71 min of cutting is not a T-slot job. Tools now "roughing Ø6", not round 2's impossible Ø20.
![T-slot: corner HIGH above Medium undercut](05_tslot_designer.jpg)

**2c. 09 six sides (Ø6×10 blind hole on every face).** Price is right this time: 6 clamps, Setup $97.50 (90 min) per job, Ø6 drill from my list, $154.01 for one and $31.17 each for 10. I'd quote about the same before margin.
The one flag is wrong: H-03.2 "hole depth / diameter 6.667 (3 places)", i.e. 40 mm deep. I checked the model: each hole is 10 mm deep and opposite holes don't meet. The checker is treating each coaxial pair as one 40 mm hole (round 1's #8, still open). It tells the designer to make holes ≤ 24 mm deep, and they already are.
![Six sides, qty 1](06_six_sides_qty1.jpg)

**2d. Demo motor mount rev A.** H-06.1 HIGH "material to wall 0.5 vs >= 1 mm" (my limit) is right and first. The Ø2 sensor hole: the quote says "no drill or end mill in the shop makes the Ø2 hole: not priced" (none of my drills is smaller than 2.5), but the card is only Medium H-01 "hole diameter out of range, Shop limit — mm". That's the same contradiction as on 03. The R0.5 pocket corners are "recommended", yet my smallest cutter is Ø3 (R1.5), so as drawn I can't make them either. The F-03 hint does use my tool: "corner radius ≥ 2 mm (the shop's tool is R1.5 mm)". The quote lists "drills Ø3.3" for the Ø3.4 clearance holes. A 3.3 drill makes a 3.3 hole, too tight for an M3 clearance.
Price: $77.43 for one, $23.80 each for 10. As cost before margin that's believable. I'd quote about $150 for one and $45 each for 10 with margin. On the machinist tiles the TOOLS list runs into PRICE EACH ("Ø5.5 Ø$23.80").
![Motor mount, machinist](07_motor_mount_machinist.jpg)

**3. Verdicts and hand-off.** On the motor mount I sent Confirm (bolt wall), "OK if they change…" (corners to R2+, with a note), "We can handle it" (Ø3.4), and Needs discussion (Ø2), each with a note. The machinist cards updated at once ("YOU CONFIRMED", "OK IF THEY CHANGE IT", "YOU CAN HANDLE IT"), and the count went to "0 awaiting you". Round 2's stuck "AWAITING YOU" is fixed. The designer sees "SHOP CONFIRMS", "SHOP: OK IF YOU CHANGE IT", "SHOP CAN HANDLE IT" and "SHOP WANTS TO DISCUSS", each with my note, and the open count dropped from 4 to 3.
"OK if they change…" opens no field for *what* the change is. It goes in the free note.
![Machinist verdicts](08_machinist_verdicts.jpg)
![Designer sees verdicts and notes](09_designer_sees_verdicts.jpg)
I exported "data (JSON)" and opened it in a fresh browser. "Open file…" is only on the designer's step 1, so as the machinist I had to switch roles to open it. Everything came back: the part, my four verdicts with notes, the price, and my whole shop form (tools, drills, rates). Opening a designer's file replaces the shop form with whatever shop is in the file. Here that was mine. If a designer sent a file checked against another shop, my guess is my own settings would be overwritten.
![Hand-off file opened, verdicts back](10_handoff_opened.jpg)

**4. AI on 03 (2 actions).**
*Review with the validator agent:* done in 144 s, $0.14 (GPT-5, 2 calls). Afterwards only **one** card was left: P-02 "straight walls, should be draft". F-04, F-07 and P-01.2 (the depth flags) were gone, and the page doesn't say why or that the agent removed them. The red "no end mill reaches 45 mm" line in the quote was still there. The reviewer dropped the flags that matter and kept the cosmetic one.
![After review: only the draft card left](11_after_review.jpg)
*Fix all with the designer agent:* done in 183 s, $0.22 (19 calls, 348k tokens in). Session total in the top bar: "AI $0.37 · 2 runs · 397k tok". The diff is shown with an "Undo this change" button, which is new and good:
```
- slot = cq.Workplane("XY").rect(8, 40).extrude(45).edges("|Z").fillet(2).translate((0, 0, 25 - 45))
+ slot = cq.Workplane("XY").rect(8, 40).extrude(45, taper=3).faces("<Z").edges().fillet(2).translate((0, 0, 25 - 45))
```
The agent's text says "3° tapered pocket (wider at top)". It's the other way round. I cut the slot shape out of the model: it is 3.3 mm wide at the top and opens out to about 6.6–8 mm near the bottom. That's a dovetail. The app's own quote now says "undercut … 4337 mm3 no straight tool path reaches" and "no end mill … reaches 45 mm deep through 3.28 mm (longest that fits: Ø3 × 12 mm)". The new U-01 card is Medium, the banner still says "Makeable", Before/After shows the price dropping $21.82 → $14.70 (−$7.12, cutting 0.86 min) and lists P-02 under "Fixed since rev A". The depth flags didn't come back on the automatic re-check either. My guess is the tapered pocket isn't recognised as a pocket any more.
It kept the 45 mm depth this time (no 45 → 6 like round 2). It still changed what the part is: an 8 mm slot became a 3.3 mm slot at the opening. Nobody can cut it now, and the app calls it cheaper.
![After fix all: diff, undo, cheaper price, undercut](12_after_fix_all.jpg)
The machinist side has a "Changes by the designer agent" panel ("AI-1 · All open flags" plus the agent's text). It repeats the agent's wrong claim ("wider at top") and gives no dimensions, no diff and no before/after. From that panel alone I'd believe the part got draft. The model view does show a visibly thinner slot.
![Machinist after fix](13_machinist_after_fix.jpg)

## Issues

| Severity | Issue | Where | Evidence | Suggested fix |
| --- | --- | --- | --- | --- |
| Blocker | Fix all tapered the slot the wrong way (`extrude(45, taper=3)` narrows upward): top opening 3.3 mm, an undercut dovetail. The agent claims "wider at top" and P-02 is shown as fixed. The price drops $7.12, though the part is now unmakeable. | Designer check, Before/After | 12, 13 | Check the draft direction geometrically (top width > bottom width) before accepting P-02. Reject any candidate that adds a U-01 undercut or a new reach failure. Block "Fixed" when the quote gains a new "Not in this price" item. |
| Blocker | Validator review silently dropped F-04, F-07 and P-01.2 on the 45 mm slot and kept only the draft card. No explanation, no "dismissed by agent" list. | Designer check | 11 | List every card the review removed, with the agent's reason, and let the user restore it. Never dismiss a card while the quote has a reach failure on the same feature. |
| Major | Can't-reach and can't-make findings live only in the quote's red "Not in this price" line. The flags say "Makeable: the shop can make it as drawn" (03 slot, motor mount Ø2 hole, R0.5 corners with a Ø3/Ø6 smallest cutter). | Check, Machinist | 03, 04, 07, 02 | Turn each "Not in this price" tool finding into a HIGH card ("No tool in your shop reaches / makes this"). Drive the banner from it. |
| Major | T-slot: a HIGH F-01 "corner radius 0 (10 places)" on (I believe) the T-slot's horizontal step edges sits above a Medium "Undercut found" with "Faces —". | 08 check | 05 | Rank no-tool-access as HIGH and first. Skip vertical-corner rules on edges a side/T-slot cutter makes. Show the undercut faces. |
| Major | Coaxial blind holes counted as one through hole: 09's Ø6×10 holes are flagged 6.67×D (40 mm), and the card tells the designer to shorten holes that are already 10 mm. | 09 check | 06 | Measure each blind hole on its own (round 1 #8). |
| Major | Machinist-side "Changes by the designer agent" panel has only the agent's text (here wrong), with no diff, dimensions or before/after. | Machinist | 13 | Show the diff and the key dimension changes (e.g. "slot top width 8 → 3.3 mm") and the price change. |
| Minor | Picking a shared profile overwrites the Custom form's Machine (and briefly Shop) name. Every check then reads "Dale's Precision · techspark-haas-mini-mill". | Machinist shop form | 02, 03 | Keep the Custom form separate from the shared profile's fields. |
| Minor | Opening a hand-off .json replaces the receiver's shop form with the file's shop, and "Open file…" isn't available on the machinist screen. | Hand-off | 10 | Ask "use the shop in this file or mine?". Add Open file to the machinist view. |
| Minor | Min wall set to 1.0 gives a W-01.3 card for a 1 mm wall with limit "> — mm". H-01 cards read "Shop limit — mm" instead of naming the nearest stocked drill. | Machinist | 01, 07 | Fill the limit, compare with ≥, and name the nearest drill (e.g. "nearest: 2.5"). |
| Minor | Quote drills a Ø3.4 clearance hole with "Ø3.3". A "To pass" hint asks for R11.25 in an 8 mm slot. Sample bracket hint says "the shop's tool is R2.99" with no such tool. | Quote, cards | 03, 07 | Open undersized drills out with an end mill (as the hint text says). Drop targets that can't fit the feature width. |
| Cosmetic | Machinist TOOLS tile overflows into PRICE EACH ("Ø5.5 Ø$23.80"). "(-0.0, -0.0, 2.5)" coordinates. | Machinist tiles, quote | 07, 03 | Wrap the tool list. Round off -0.0. |

## Fixed since round 2

- Shop form is used: tools with reach, drills, min wall and rates change flags and price, and Save re-checks (01). Round 1's "fields ignored": fixed.
- Shared profiles show their tools, drills and machine (02): fixed.
- Prices: qty 1 vs 10 now differ properly ($66.68 vs $21.82 on 03, $154 vs $31 on 09), with a Breakdown showing programming and setup per job and an honest "Not included" line. Round 1–2's "$6 one-off": fixed.
- Tool choice: no more Ø32 in an R3 pocket or Ø20 through an 8 mm neck. Tools come from my library (Ø6/Ø12, Ø6 drill for Ø6 holes).
- Reach: the "no tool reaches 45 mm through 8 mm" finding now exists, but in the quote only, not as a flag (see Still broken).
- Before/After compares against my own rev A, the part is named after the file, and intent max size is the part's own (03, 12).
- Machinist card status and counter update on Send (08). The designer sees every verdict with its note (09). The JSON hand-off round-trips verdicts and notes (10).
- AI: the review finished (144 s, not 11 min and a failure), costs are shown per run and in the top bar, the fix shows a diff with "Undo this change", and the depth was kept at 45 mm (12).
- Undercut card has a plain title ("Undercut found") instead of "absence out of range".

## Still broken from earlier rounds

- No tool-reach **flag** (rounds 1–2): the finding is in the quote, but the cards say "Makeable" (03, 04).
- Real killers ranked low (rounds 1–2): the undercut is still Medium and below a HIGH corner card (05).
- AI fix changes what the part is (round 2 Blocker): 45 → 6 mm depth is gone, but now an 8 mm slot became a 3.3 mm dovetail, applied straight away and shown as cheaper (12).
- Coaxial holes (round 1 #8): still merged (06).
- Undercut and special tooling are not priced (C4), only declared. Fine as a known limit, but the price drops when the AI adds one.

## What worked well

- Shop form: tool table with reach, drill list, rates and stock $/kg, plus the "Saved. The part is re-checked and re-priced" line. This is how I'd want to set up a shop.
- The quote Breakdown reads like a real quote sheet: per-job vs per-piece lines, programming and setup minutes, stock size and weight, and a plain "Not in this price" in red.
- The six-sided part priced 6 setups correctly. Qty 1 vs qty 10 behaves like a shop.
- Verdict loop: four distinct answers, notes travel both ways, and both sides show the status at once.
- JSON hand-off brings back everything, including my shop.
- AI runs are now fast (2–3 min), costed, and undoable, with the diff in view.

AI actions used: 2 of 2, both on 03_deep_narrow_pocket. "Review with the validator agent": 144 s, $0.14 (GPT-5, 2 calls, 19.6k in / 13.1k out). "Fix all with the designer agent": 183 s, $0.22 (19 calls, 347.7k in / 16.6k out). Top bar total: AI $0.37 · 2 runs · 397k tok.
