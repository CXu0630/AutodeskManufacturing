# Usability test: "Dale" (job-shop lead, 25 years CNC, doesn't read code)

App: Manu-Sense at http://127.0.0.1:8000, branch `pcw-zephyr` @ 990f5ed, 2026-12-01. Screenshots in the session scratchpad, `usability-dale/`.

## Summary
Dale's verdict: "It finds the thin wall and the angled hole, but it buries the real killers (a 50:1 wall, a T-slot cutter that can't get in, a slot no tool of mine reaches) under rule-code noise. It ignores what I type into my shop settings, and $6 for a one-off is a fantasy. I'd still pick up the phone."

Scores (1–5): shop setup 2 · flag accuracy 2 · price believability 1 · confirm/override workflow 3 · quoting usefulness 1

## Task by task
**1. Landing.** Clean; roles clear. Footer "stub analyzer" → "it's guessing". Nothing says who or what sets the price.

**2. Shop setup.**
- Custom form: Min wall 1.5 → 3.0 and Rate $85 → $150/h changed nothing (wall limit stays 0.762 mm, price $5.97). Cards say "Shop limit >= 0.762 mm" next to his "Min wall 1.5": "so which is it?"
- YAML profiles (TechSpark, demo, FabriCAD): picking one hides the tool table, limits and rate behind ~30 lines of provenance text. Profiles do change flags, but only after the designer re-runs the check (part 03 under demo-3axis gained F-03; depth/tool 15 → 11.25). "Save shop profile" doesn't re-check and doesn't say a re-check is needed.
- 5-axis toggle removed U-01 on the angled hole (correct); the machine label still says "3-axis vertical mill".
- Material Steel 1018 left the price at exactly $10.88; the designer intent still showed Aluminum.
- Nothing marks which fields are actually used.

**3. Parts.**
- **02 thin wall:** two HIGH cards for the same 0.5 mm wall (H-06.1, W-01.1) plus three medium corner/depth cards. The real killer, 25 mm tall at 0.5 mm (50:1), is only in the designer's person list (`W-02 … 50.0 is not <= 10`); the machinist screen doesn't show that list. $5.97, 8.5 min, cut with Ø32, which can't finish R3 corners.
- **03 deep narrow pocket (8 mm slot, 45 deep):** all four flags MEDIUM. His library tops out at Ø6 × 24 mm reach, so nothing reaches, yet no "no tool reaches" flag. Tools metric says Ø8 while F-07 uses a 3 mm tool. $6.00: "That's an EDM or a necked long-reach job. Not $6."
- **06 angled hole:** A-03, H-07.1 and U-01 are three cards for one fact; U-01 reads "absence True vs —". H-03.2 (4.45×D) is a false alarm for a Ø6 through-drill in aluminium. $10.88 with 2 clamps: most believable relatively, low absolutely.
- **08 closed T-slot:** top cards are HIGH "corner radius 0 (10 places)" on the hidden groove; a T-slot cutter leaves square corners anyway (noise). The real problem, a ~19 mm cutter head that can't enter an 8 mm neck closed at both ends, is U-01, last and MEDIUM. $5.94, one clamp, Ø20 tool, which can't pass the 8 mm opening.
- **09 six sides:** 6 clamps correct; 24.4 min including setup (~4 min per setup), $14.21. Only flag: H-03.2 "6.667 (3 places)". Holes are Ø6 × 10 deep (1.67×D); 6.667 = 40/6, so opposite blind holes are treated as one through hole: false alarm.

**4. Confirm/override.** Notes reach the designer clearly (MACHINIST note box; SHOP CONFIRMS / CAN HANDLE IT / WANTS TO DISCUSS badge): the best part of the app. Problems:
- Confirm without a note shows SHOP CONFIRMS to the designer while the machinist card stays AWAITING YOU and the count doesn't drop.
- Badges read "YOU CONFIRMS", "YOU WANTS TO DISCUSS".
- No "can do if you change X" verdict: "T-slot OK if you add an entry hole" had to go under "We can handle it", which turns green and leaves the designer's open count.
- Reload wipes the part and all verdicts; designer and machinist share one browser, so no real hand-off.

**5. Quoting.** Qty 1, 10 and 100 all give $14.21; the validator says "A-10: production volume not given" though the intent says Qty 10. No material cost; steel vs aluminium differ by $0.08; stainless and Delrin give no price. Lead time fixed at 5 days. No tolerance, finish or stock fields; no setup vs run vs material breakdown.

**AI button (one click):** inline error with the raw OpenAI exception text.

## Issues
**Functional bug / wrong result**
- **Blocker:** Custom shop limits (min wall, min drill, drill depth) and Rate are ignored; card limits contradict the form. Use them, or disable and label "not used".
- **Blocker:** price ignores quantity, setup per batch and material; a one-off is ~$6. Price setup per job (programming + setup × clamps) separately from run time × quantity; add stock material cost.
- **Major:** no tool-reach or tool-access check against the shop's library (03 all MEDIUM; 08 T-slot entry not checked). HIGH flag when no tool reaches the depth or the cutter can't enter.
- **Major:** coaxial blind holes merged into one through hole (09, 6.667×D).
- **Major:** cost model tool choices wrong: Ø32 in a pocket with R3 corners, Ø20 through an 8 mm neck, Ø4 for Ø6 holes; the cost tool differs from the F-07 tool.
- **Major:** confirm without a note: designer sees SHOP CONFIRMS, machinist card stays AWAITING, count doesn't drop.
- **Major:** W-02 (50:1 wall) hidden in the designer's person list, never reaches the machinist.
- **Minor:** title "Sensor bracket · rev A" and max size 80×50×20 for every pasted part; Before/After against the sample.
- **Minor:** two material sources (designer Steel vs "Checked against" Aluminum).
- **Minor:** U-01 on the angled hole duplicates A-03 and H-07.1.
- **Minor:** reload loses all work.

**Usability**
- **Major:** machinist cards in rule-engine language ("F-03 should, cost: … margin -1.13333", "Proposed = null", "absence True vs —", unitless "Measured 32", face numbers). Give him the plain sentence plus shop terms ("needs Ø1 mm end mill 16 mm deep").
- **Major:** one physical problem split into 2–3 cards (H-06.1 + W-01.1; F-02.2 + F-03 + F-04; A-03 + H-07.1 + U-01). Group by feature.
- **Major:** severity doesn't follow shop reality: unmakeable (undercut with no entry, out of reach) is MEDIUM while cosmetic radius items are HIGH. Rank "can't make" > "needs special tool or setup" > "costs more".
- **Major:** YAML profiles hide tools, limits and rate behind provenance text. Show them read-only, provenance collapsed.
- **Minor:** no "re-check with my shop" button; no "OK if you change X" verdict; "stub analyzer" footer; raw API exception on AI failure.
- **Cosmetic:** "YOU CONFIRMS", "YOU WANTS TO DISCUSS"; "3 0 high" reads as 30.

## Shop-knowledge findings
- **Sensor bracket sample:** 1.0 mm wall 16 mm tall raises no wall card, while R0.5 corners 16 mm deep (32:1) are only MEDIUM. That needs a Ø1 end mill 16 mm deep: in practice "can't". Should be the top HIGH.
- **02:** 0.5 mm wall at 25 mm tall is a hard no; the 50:1 ratio matters more than the 0.762 mm minimum. Raise to 1.5–2 mm.
- **03:** 45 mm deep 8 mm slot with R2 corners needs ~11×D reach: "can't with my tools", or wire/sinker EDM.
- **06:** fine as one flag: sine vise or angle plate, spot first, one extra setup. 4.5×D through-drill in aluminium is not a problem.
- **08:** square corners in a T-slot are normal; the issue is getting the cutter in (needs a plunge/entry pocket as wide as the head). Price must include a T-slot cutter and a second operation.
- **09:** six faces ≈ 6 setups (or 2 on a 4th/5th axis). A one-off with 6 × 10–15 min setups plus programming is roughly $150–250, not $14.
- **Prices in general:** $6–14 per piece is roughly material plus a few minutes of spindle. A one-off in aluminium is never under ~$60–100 once programming, setup, deburr and the blank are in. Steel at +$0.08 over aluminium is wrong; 1018 is ~2–3× the cycle time.

## What worked well
- Every intentionally bad part got its defect raised somewhere.
- Flagged faces highlighted on the 3D model; clear face-to-card link.
- Notes and verdict badges reach the designer, attached to the right issue.
- Designer-side explanations are plain English with "Yours vs Shop limit".
- Profile and 5-axis changes flow into the checks.
- Clamp counts right on 09 (6) and 06 (2).
- Unsupported materials say why there's no price instead of inventing one.
