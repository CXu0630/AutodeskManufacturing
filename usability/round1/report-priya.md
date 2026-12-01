# Usability test: "Priya" (2nd-year ME student, first machined part)

App: Manu-Sense at http://127.0.0.1:8000, branch `pcw-zephyr` @ 990f5ed, 2026-12-01, viewport 1280×800. Screenshots in the session scratchpad, `usability-priya/`.

## Summary
Priya's verdict: "It found real problems in my plate and I fixed 5 of 6. But I didn't understand half the words, I had to guess the numbers, and twice it told me my part was ready when it wasn't." Each card says why a feature is a problem, which teaches something, but nothing says which hole is meant, which line to change, or what value to use. Checks of the wrong model, or of a 2 m part, show as success.

Scores (1–5): onboarding 2, understandability of issues 2, actionability 2, error messages for beginner mistakes 2, learning value 3.

## Task by task

**1. First visit.** Landing page clear. Footer "Prototype · stub analyzer" reads as "fake results?". No help, glossary, tooltips or links anywhere. Step 2 shows a red "3" before any check ("3 what?"). "rev A", "Label geometry", "Face / Edge / Point" unexplained. Code box about 300 px wide; lines cut off.

**2. Motor mount sample, fixing it herself.**
- 6 issues. ISS-001 and ISS-002 have the same title and point at the same corners: she thinks it's a duplicate.
- Hole cards don't say which hole ("Yours 10 / <= 4" was the 1.2 mm pin hole). Clicking a card scrolls the model off screen; clicking a red face selects its card, but the outline is subtle.
- **Took a ratio literally:** "Yours 0, Shop limit >= 1.3" → she set `SLOT_CORNER_R = 1.3` → "Yours 0.867, >= 1.3". The limit is a ratio to the nearest standard tool radius, whose size the card never gives. Trial and error: 2 passed.
- `PIN_D = 3` cleared two issues; count 6 → 2 → 1 with a green "−4". Rewarding, but nothing says which issue was fixed, and IDs renumber after each check.
- "Hole: bottom geometry out of range — Yours flat, Shop limit conical_standard_drill_point" is an identifier, not advice (CadQuery `hole()` only makes flat bottoms). Her guesses: make the side hole through (2 new issues, +$3.80, +2 clamps), then `SIDE_HOLE = False`, deleting the M4 hole the part needs → "Ready for the shop", −$1.86, no warning. Lesson learned: deleting features is the fix.
- Cost stayed $13.31 through the radius and pin fixes: "fixing things doesn't save money?"
- "15 items need a person's judgment" is raw developer output ("set context.inputs.through_hole_allowed", "unrecognized faces [8, 9, 10, 11]… no recognizer claimed"). She thinks she must edit a config file and gives up. Count went 15 → 18 after her fixes, unexplained.
- One AI click: "No change applied: no OpenAI credentials: set OPENAI_API_KEY (…)" in green. "Green, so it worked? Do I need to buy something?"

**3. Her own plate and test parts.**
- Her plate (60×40×8, 4 × Ø3, a Ø1 hole, sharp pocket): caught correctly. But heading "Sensor bracket · rev A", "Max size: 80 × 50 × 20 mm" (from the sample), Before/After against the sample ("+3 issues": she thinks her part got worse). "pocket depth / corner radius — Yours —" can't be acted on. "As H-03.1" means nothing.
- 04_small_deep_hole: identical-title cards told apart only by the number; "may need gun drilling" means nothing.
- 07_narrow_gap: the real defect (1 mm gap) is only in the hidden person list. The visible card ("cavity depth / cavity width too large, Yours 8") paints the whole pocket red, so she makes the pocket shallower: the wrong fix. "Width profile: Yours straight, Shop limit wider_at_top" means nothing.

**4. Beginner mistakes.**
- No `part`: excellent message. Typo: AttributeError, fine. SyntaxError: no line number. **But the old model stays and Check stays enabled: checking silently runs on the old sample** and shows 3 issues about a part she didn't write.
- Units in metres (0.06 × 0.04 × 0.008): builds a 0.06 mm part, **$0.00**, 0 clamps, no "did you mean mm?". Cards "Yours 0.018 mm", "Part: absence out of range — Yours True".
- Plain box: "Ready for the shop", **$0.00** ("free").
- 2 m bar: "Ready for the shop", **$5.87**, cheaper than her plate. No machine-size check; the stale "Max size" isn't checked either.

**5. Labelling "these 4 holes must line up with the motor".** Clicking a hole works ("Face 7, Cylinder · R4 mm · axis Z": she doesn't know R4 is the counterbore). **Only one face can be selected:** shift-click replaced the first, so her label covers 1 of 4 holes without her knowing. "CHECKED"/"NOTE" tags beside empty radio buttons read as "already ticked". "Locked / ± Tolerance / Prefer / Free" understandable. The "Whole part" tab is friendly but easy to miss.

**6. Cost.** Metric strip (Unit cost, Lead time, Issues, Clamps, AI cost) has no explanation. She doesn't know what a clamp is or that cost depends on clamps, features and removed material rather than on fixing issues. "Lead time 5 days" never changes. "AI cost" worries her. $0.00 for a box and $5.87 for a 2 m bar destroy trust.

## Issues

### Functional bug / wrong result
| Sev | Issue | Fix |
|---|---|---|
| Blocker | After a failed build, Check silently checks the previous model | Disable Check (or error) while the code doesn't match the last good build |
| Blocker | 2000 mm part is "Ready for the shop", $5.87; machine size not checked | Check bbox against machine travel/stock; flag High |
| Major | Part in metres (0.06 mm): $0.00, no scale warning | Warn below ~1 mm or above machine size ("did you mean mm?") |
| Major | Plain box $0.00, 0 clamps | Price at least stock plus one facing setup |
| Major | Pasted code keeps the sample's title, max size and rev A baseline | Reset when the code is replaced rather than edited |
| Major | Narrow gap hidden in the person list; visible card highlights the whole pocket | Highlight the gap faces; promote the gap rule to a card or link them |
| Minor | AI failure in green | Error colour |
| Minor | "Yours —" when the radius is 0 | "∞ (sharp corner)", or merge with the radius card |
| Minor | "edited by fixes" after hand edits | "edited by you" |

### Usability
| Sev | Issue | Fix |
|---|---|---|
| Major | Ratio limits read as mm | Target in mm ("corner radius ≥ 1.95 mm; the shop's tool is R1.5") |
| Major | No feature name or code line; same-title cards repeat | Name the feature ("pin hole Ø1.2 at (28, 0)"), zoom to it on click, one card per feature |
| Major | Raw identifiers as limits (conical_standard_drill_point, wider_at_top, planar, True) | Plain sentence plus what to do in CadQuery |
| Major | Person-judgment list is developer text | Questions she can answer ("Can this hole go through? Yes/No"); hide internal items |
| Major | Deleting a needed feature gives "Ready for the shop" | "Features removed vs rev A" in Before/After; suggest labelling important features |
| Major | No multi-select: a label meant for 4 holes covers 1 | Shift-click or "select similar holes"; show the count |
| Major | No help, glossary or tooltips; cost/clamps unexplained; lead time a hidden placeholder | Hover help, glossary link, "estimate not available" |
| Minor | AI error is a raw SDK message | "AI fixes aren't set up on this server. Fix by hand using the card." |
| Minor | IDs renumber; no per-issue "fixed" confirmation | Stable IDs; "Fixed since last check: …" |
| Minor | "CHECKED"/"NOTE" tags beside empty radios | "enforced" / "note only" |
| Minor | Step 2 red count before any check | Hide until checked |
| Minor | SyntaxError without line number | Show and highlight the line |
| Cosmetic | Narrow editor; model sometimes zoomed past the part | Widen or wrap; fit to view |
| Cosmetic | "stub analyzer" footer | Remove |

## Jargon (where → plain replacement)
- Internal vertical corner → "inside corner of a pocket or slot, seen from above"
- Corner radius / nearest standard tool radius → "how much rounder your corner is than the cutter (R1.5 mm here)"
- Chatter → "the tool vibrates and leaves a rough surface"
- shall / should → "must" / "recommended"; Shop limit → "what the shop can do"
- As H-03.1, F-02.1 → drop, or "same rule as the deep-hole one above"
- Blind drilled hole → "hole that doesn't go all the way through"
- conical_standard_drill_point → "the pointed bottom a drill bit leaves"
- Reaming → "finishing a hole to an exact size"; Gun drilling → "special drilling for very deep holes (expensive)"
- Chip evacuation → "getting the cut metal out of the hole"; Tool deflection → "the cutter bends"
- Cavity → "pocket, slot or gap"; Width profile / wider_at_top → "the walls slope outward (draft)"
- Entry face type curved/planar → "the drill starts on a curved surface instead of a flat one"
- Undercut / "absence out of range" → "a spot the cutter can't reach from above"
- Clamps → "times the part is re-clamped in a new direction (each one adds cost)"
- Lead time → "days until the part is ready"; AI cost → "cost of the AI helper (only when you use it)"
- rev A → "your first version"
- Face 7, Cylinder · R4 mm · axis Z → "hole wall, Ø8 mm (counterbore)"
- Counterbore, M4 tapped → "stepped hole for a screw head" / "hole with a thread for an M4 screw"
- Position fixed: "Axis may not move" → "the hole centre must stay where it is"
- CHECKED / NOTE → "enforced" / "note for the machinist"; ± Tolerance needs an input hint
- Person-judgment list (review-only, recognizer, callout, burr relief, tangent blend, dog-bone, blank type, production volume, shop profile, catalog, machinability, rigidity) → plain questions
- Shop A · 3-axis vertical mill → "the shop's milling machine (cuts from the top)"
- Stub analyzer → remove

## What worked well
- Clear landing page and two-step flow; the "Whole part" form is friendly.
- Every card has a "why" sentence; Priya learned from it.
- "Yours vs Shop limit" side by side and High/Medium colours on the model.
- Fast edit-rebuild-check; the green "−4", falling count and Before/After thumbnails are motivating.
- Build errors under the editor; the missing-`part` message is excellent.
- Face selection shows geometry; the label form reads naturally once understood.
- Every intended defect in the sample and in test part 04 was detected.
- The server stayed responsive with three testers at once.
