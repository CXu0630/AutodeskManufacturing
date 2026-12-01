# Usability test: "Maya" (designer, little CNC experience)

App: Manu-Sense at http://127.0.0.1:8000, branch `pcw-zephyr` @ 990f5ed, 2026-12-01. Driven by an agent with Playwright (Chrome, 1400×900). Key screenshots are in this folder; the rest are in the session scratchpad (`usability/`).

## Summary

Maya's verdict: "Good-looking, and clicking a card lights up the right faces, but I still can't tell if the shop will take my part, what number to change, or why it costs what it does. Some numbers look made up ($0.00, 5 days, the same price in stainless)."
- Strong points: "Ready for the shop" on the clean part, labels that survive a rebuild, and clear syntax errors.
- Weak points: no overall verdict, poor ranking of issues, no explanation of the price, and stale state that isn't handled.

| Area | Score (1–5) |
| --- | --- |
| Findability | 4 |
| Clarity of issues | 2 |
| Clarity of cost | 1 |
| Intent labelling | 4 |
| Error handling | 2 |

## Task by task

**1. First impression** (t1_first.png). Clear: two roles, three steps each, "Enter as designer". The footer says "Prototype · stub analyzer · 2 sample parts", so Maya wonders whether the results are fake. That text is out of date: per the README the validator is real.

**2. Built-in sample** (t3_check_full.png). The check returns in about 1 s with three MEDIUM cards, all about the same four pocket corners, and no verdict.
- Values are unitless ratios: "Yours 0.167 / Shop limit >= 1.3" and "Yours 32 / <= 4". Maya can't map them to a CadQuery value.
- One description ends "As F-02.1." (a rule ID).
- The price is $11.25 with no breakdown. Clicking or hovering it does nothing.
- "AI cost — none yet" reads as an AI price estimate; it is LLM spend.
- "Lead time 5 days" is a placeholder (per the README) shown as real.

**3a. 01_sharp_corners** (t8_01_check_full.png). The expected findings appear (F-01, F-02.1, plus F-03 and F-04). Problems:
- 7 cards for 2 problems. Three cards have the identical title "corner radius too small (4 places)", with no pocket or slot name.
- The R0 pocket shows "Yours —" on the depth/radius card.
- The title stays "Sensor bracket · rev A" and max size stays 80×50×20, both from the sample.
- Before/After compares against the sensor-bracket sample (−$5.10, +4 issues).
- The code panel says "edited by fixes" although no fix was applied.
- Card → face highlighting works (t9_card3.png). Face → card works too but is subtle: only a thin border, and the fix button changes to "fix · ISS-001".
- **Trap found first** (t7_nobuild_check.png): after pasting, Check part without Build silently checked the old sample and dropped her code.

**3b. 05_hole_near_edge** (t13_iss1.png). Correct findings (H-05.2, H-06.1), and the face highlighting is exact: the best moment of the test. Problems:
- "Yours 0.705 / ≥ 0.75" should read as a percentage of the hole inside the material.
- A stray "Not stated" appears in a description.
- The third card is titled "Part: absence out of range", "Yours True" (a raw template leak).

**3c. 08_undercut** (t15_iss4.png). U-01 is caught, but:
- It is the last card, rated MEDIUM, with the same "absence out of range / True" title.
- Two HIGH cards about the hidden slot's corners (10 places) sit above it. Their faces are internal, so the highlight is invisible.
- The price, $5.94, is the cheapest of all parts tested, with no note that the undercut isn't priced.
- There are 34 "person's judgment" items.

**4. Intent label** (t16_selected.png, t17_rb_built.png, t17_rb2_built.png).
- Face picking and the label form are clear. "Add label" is disabled with no hint until a "what must hold" option is chosen. The "CHECKED" tags look like checkbox state.
- After changing the box to 90 mm and rebuilding, the label survives ("RE-ATTACHED (MOVED)").
- The "Position fixed / LOCKED" face did move, and nothing warns her.
- After a second edit (fillets), the selection still says "Face 5" but now points at a different face (−Y). The label itself correctly moved to Face 9 (+X).

**5. Fix flow** (t18_fix_end_full.png). Clicked "Ask the agent to fix the first flag" once.
- The page jumps to "working… a few minutes".
- Then a 502 appears **in green** (the success colour), in monospace, with raw wording: "no OpenAI credentials: set OPENAI_API_KEY (Missing credentials…)".
- The buttons stay enabled.
- There is no non-AI guidance anywhere, such as "set the radius to ≥ X mm".

**6. Before/After** (t19_check_full.png). On the sample, changing CORNER_R from 0.5 to 3.0 gives a clear side-by-side view.
- Cost, issue count and clamps don't change ($11.25, 3 → 3), although the cards changed: F-02.1 cleared and a new depth/tool card appeared. Nothing points this out. Maya: "I fixed it and nothing improved?"
- With a pasted part the baseline is wrong (see 3a).

**7. Clean plate** (t20_00_check.png). The green "Ready for the shop · No manufacturability issues" is clear. The "12 items need a person's judgment" line beneath it is unclear (who must act?), and when expanded it is jargon ("no recognizer", "set context.blank.type").

**8. Machinist** (t21_machinist_full.png, t24_fabricad.png, t25_designer_view.png).
- Designer intent and label reasons are shown well.
- The machinist sees the cost explanation the designer lacks (clamps "milling + drilling", cycle time, tools).
- Flags leak internals: "Proposed = null", "F-01 shall, feasibility … margin 0.", "Faces 6, 7, 8, 9".
- Setting min wall to 3 mm doesn't flag the sample's 1.0 mm wall. The README says this is by design (Custom-form limits are unused), but the field is editable.
- Picking a YAML profile doesn't re-check until Save, and it hides the tool fields.
- Stainless 304 keeps $11.25 and 17.5 min. The designer's intent still says Aluminum 6061 while the footer says Stainless 304.
- "We can handle it" plus a note reaches the designer card, which works nicely.
- **Bug:** a designer note sent on ISS-005 appears under both ISS-004 and ISS-005 (same rule, F-03).
- A page reload loses all work: code, labels, profile.

**9. Errors** (t27_syntax.png, t27_nopart.png, t27_runtime.png, t27_check_broken.png).
- A syntax error gives a clear red line.
- A missing `part` gives a clear message, but `result = …` is accepted although the help text says `part`.
- A bad fillet gives "OCP.Standard.Standard_Failure: BRep_API: command not done", with no line number.
- The old model stays on screen with no stale mark.
- Check after a failed build reports "Ready for the shop, $0.00, 0 clamps" for the last good model, a plain block.

## Issues

### Functional bugs (wrong or misleading results)
| Sev | What | Where | Evidence | Fix |
|---|---|---|---|---|
| Major | Check after editing without Build, or after a failed build, checks the previous model | Step 1 → Check part | t7_nobuild_check.png, t27_check_broken.png | Build automatically on Check, or disable Check while the code is unbuilt or broken |
| Major | After pasting a new part, the Before/After baseline is still the sample's rev A; the title and max size stay the sample's | Step 2 §04, header, intent | t8_01_check_full.png | Reset rev A, title and envelope when the code is replaced by a different part |
| Major | The undercut is MEDIUM and listed last, below hidden-edge corner cards, and is priced cheapest | 08 | t15_iss4.png | Rank feasibility (U-01) HIGH and first; mark the cost "excludes undercut / special tooling" |
| Major | Stainless 304 costs the same as aluminium; intent material and checked material disagree | Machinist Save → designer | t25_designer_view.png | Say "cost: aluminium/steel only" or "n/a"; sync the material between roles |
| Major | $0.00 unit cost and 0 clamps for a plain block | Metrics | t27_check_broken.png | Floor at stock plus setup cost, or say "no machining estimated" |
| Minor | A note on one card appears on every card with the same rule | Note → Machinist | t21_machinist_full.png | Key notes by issue ID |
| Minor | After a rebuild, the selection keeps the face index, which now names a different face | Step 1 | t17_rb2_built.png | Re-match the selection like labels, or clear it |
| Minor | A LOCKED "Position fixed" face moved by a code edit, with no warning | Step 1 | t17_rb_built.png | Warn "your locked face moved 5 mm" |
| Minor | "edited by fixes" shows with no fix applied | Step 2 code panel | t8_01_check_full.png | Say "edited by you" or "pasted" |

### Usability
| Sev | What | Where | Evidence | Fix |
|---|---|---|---|---|
| Blocker | No overall verdict (makeable or not) unless there are 0 issues | Step 2 | t3_check_full.png | Headline: "Can't be made as drawn: N blocking" / "Makeable, N cost tips" |
| Major | Cards don't say what to change: unitless ratios, rule text | Cards | t8_01_check_full.png, t13_iss1.png | Translate to the model value: "radius 0.5 mm → ≥ 4 mm (6 mm cutter)" |
| Major | Duplicate cards with identical titles and no feature name | Cards | t8_01_check_full.png | One card per feature, with its rules inside |
| Major | No cost breakdown for the designer (the machinist has one) | Unit cost tile | t3_check_full.png vs t21_machinist_full.png | Click or hover to show clamps, setup, cutting time, rate |
| Major | Template and debug leaks: "absence out of range", "True", "Not stated", "As F-02.1.", "Proposed = null" | Cards, both roles | t15_iss4.png, t21_machinist_full.png | User-facing titles for presence rules; hide null fields |
| Major | The AI failure is shown in green, as a raw env-var or SDK message; the page jumps; buttons stay live | Fix buttons | t18_fix_end_full.png | Red: "AI fixes aren't set up on this server." Disable the buttons when no key is configured |
| Major | The placeholder "5 days" lead time is shown as real | Metrics | Step 2 screenshots | Hide it, or label it a placeholder |
| Major | Machinist min wall, min drill and rate fields are editable but unused | Custom form | t21_machinist_full.png | Remove them, or mark them "not used yet" |
| Minor | Highlighted internal faces are invisible | 3D view | t15_iss4.png | X-ray or section view when occluded |
| Minor | "N items need a person's judgment" is jargon, and it isn't clear who acts | Under metrics | t20_00_check.png | Split into "for you" / "for the shop", in plain words |
| Minor | Runtime CadQuery error has no line number, and the old model shows with no stale mark | Step 1 | t27_runtime.png | Show the traceback line; grey the old model |
| Minor | Reload loses all work | App | t4_reload.png | Persist the session in localStorage |
| Minor | The "AI cost" tile reads as a part-cost estimate | Metrics | t3_check_full.png | Rename it "AI usage ($)" |
| Minor | Face → card link is subtle (no scroll or pulse) | 3D click | t11_click2.png | Scroll the card into view and pulse it |
| Minor | "Add label" disabled with no reason; "CHECKED" tag is ambiguous | Label panel | t16_selected.png | Add a hint; rename the tag "enforced" |
| Cosmetic | Footer "stub analyzer · 2 sample parts" is out of date | Landing | t1_first.png | Update the text |
| Cosmetic | Long code lines are cut off; help text says `part` but `result` works | Step 1 | t6_pasted.png | Wrap or widen the editor; mention `result` |

### Against the test parts' expected findings
01, 05, 08 and 00 match `test-parts/README.md` (F-01/F-02.1; H-06.1/H-05.2/H-05.1; U-01; 0 issues). No hard defect was missed. The problems are in ranking and presentation (08), not detection.

## What worked well
- The landing page makes the start obvious.
- Card ↔ face highlighting on visible features (05 is excellent), with a clear legend.
- Face picking and the label form: clear options, and a "why" field that both the machinist and the agent read.
- Labels survive rebuilds and say "re-attached (moved)".
- The clean part gets an unambiguous green "Ready for the shop".
- Syntax and missing-`part` errors are clear and shown next to the code.
- The machinist's "We can handle it" plus a note shows on the designer's card, closing the loop.
- Build and check each took about 1 s.
