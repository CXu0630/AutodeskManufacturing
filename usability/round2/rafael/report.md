# Usability test round 2 (AI on): "Rafael, senior DFM engineer"
App line (pcw-zephyr @ 990f5ed, 2026-12-01, AI on gpt-5).

## Summary
"The AI kept my dowel diameter and its fix is sound. But I can't see the diff, the designer view never shows which rule each change answers, and the review threw away two judgment items without saying why. I'd use the machinist view as my audit trail, but it forgets everything once a flag clears."

| Area | Score (1–5) |
| --- | --- |
| Traceability of AI changes | 2 |
| Intent enforcement | 3 |
| Correctness | 4 |
| Review usefulness | 2 |
| Reporting / export | 1 |

## Task by task

**Landing and part 1 setup.** I entered as Designer, pasted `05_hole_near_edge.py` and clicked Build model. The model updated to 60 × 40 × 12 mm, but the title still says "Sensor bracket · rev A", the sample I never chose.
![landing](01_landing.jpg) ![pasted](02_p1_pasted.jpg) ![built](03_p1_built.jpg)

**Labelling the hole.** Clicking the near-edge hole selected "Face 8 · Cylinder · R4 mm". Under "What must hold", the options are radio buttons, so one label can carry only one of Diameter fixed or Position fixed. Both show a "CHECKED" tag, which reads like a checkbox. On my first exploratory try I clicked "Position fixed" to turn it off and ended up with a Position label instead of a Diameter one. In the real run I chose Diameter fixed, ± Tolerance 0.01 mm, why "Press fit for a dowel pin. Diameter must stay 8.00 mm."
![label form](04_p1_label_form.jpg) ![label added](05_p1_label_added.jpg)

**Check.** There were 3 cards: partial hole 0.705 vs ≥ 0.75 (HIGH), material to wall 0.4 vs ≥ 0.762 mm (HIGH), and "Part: absence out of range" with "Yours True / Shop limit —" (MEDIUM, wording unreadable). The designer cards show only ISS-001..003, with **no rule IDs**. Two explanations end in a stray "Not stated". Before / After compares against **the sample sensor bracket's rev A** ($11.25, 3 issues), not the part I pasted, so the "−$4.44" saving is fake. The "12 items need a person's judgment" list does use rule IDs.
![check](06_p1_check.jpg) ![judgment list](07_p1_judgment_list.jpg)

**Machinist view before the fix.** This is where the rule IDs are (H-05.2, H-06.1, H-05.1), with margins such as "H-06.1 shall … 0.4 vs >= 0.762 mm, margin -0.362". It also shows filler: "Proposed = null" and "Rule — · H-05.1 (should): None". The shop profile says **MIN WALL 1.5 mm**, but the check uses the 0.762 mm ruleset limit.
![machinist before](12_p1_machinist_before_fix_ruleids.jpg)

**AI #1, fix-all.** Details are under AI fixes. Afterwards: 0 open, "Ready for the shop", and a prose summary. The label chip now reads "Face 6 … RE-ATTACHED (MOVED)", which is good. The Current code panel is narrow and clips the lines, so I can't see the changed numbers in the UI. There is no diff view.
![before fix-all](08_p1_before_fixall.jpg) ![running](09_p1_fixall_running.jpg) ![result](10_p1_fixall_result.jpg)

**Machinist view after the fix.** It shows "Nothing to review · This part passes every check". It has no record that an AI changed the part, what changed, or which rules drove it. The label still shows RE-ATTACHED (MOVED).
![machinist after](11_p1_machinist.jpg)

**Part 2, thin wall.** After paste, Build and Check there were 5 cards: H-06.1 and W-01.1 (0.5 vs 0.762 mm), and F-03, F-04, F-07. W-02 is **not** a card. It appears four times in the judgment list as "low-confidence geometry"; three say "script says pass" and one says "script says fail. wall_height / wall_thickness 50.0 is not <= 10".
![built](14_p2_built.jpg) ![check](15_p2_check.jpg) ![judgment](16_p2_judgment_list.jpg) ![before review](17_p2_before_review.jpg)

**AI #2, Review with the validator agent.** Details are under AI fixes. The cards are unchanged (still 5 open). The judgment list went from 15 to 10 items. The four W-02 lines were merged into one well-reasoned line, but W-02 stays in the list and was not promoted to a finding. T-07.2 and M-01.1 disappeared with no explanation. The only visible summary is the generic "judgment calls settled where the evidence allowed."
![running](18_p2_review_running.jpg) ![result](19_p2_review_result.jpg) ![judgment after](20_p2_judgment_after_review.jpg) ![machinist](21_p2_machinist.jpg)

**Reporting / export.** I found no export, download or report button in either role. The visible text contains no "export", "download" or "pdf".

## AI fixes

**AI #1: "Fix all with the designer agent" on part 1** (labelled hole: Diameter fixed ± 0.01)
- Wall time was about 110 s. The UI showed "GPT-5 · 7 calls · 71.7k in · 6.5k out · $0.08 to generate", and the top bar showed "AI $0.08 · 1 run · 78.2k tok" (10_p1_fixall_result.jpg).
- I captured the diff from the `/api/fix_all` response. The UI does not show it.
  ```
  -        .faces(">Z").workplane().pushPoints([(-30 + 4 + 0.4, 0)]).hole(8)
  -        .faces(">Z").workplane().pushPoints([(30 - 2.4, 10)]).hole(8))
  +        .faces(">Z").workplane().pushPoints([(-30 + 4 + 0.8, 0)]).hole(8)
  +        .faces(">Z").workplane().pushPoints([(30 - 4.8, 10)]).hole(8))
  ```
- **Fixed the issues?** Yes. All 3 cleared. Both holes now have 0.8 mm of material to the wall, and the partial hole became a full hole.
- **Labelled diameter?** Unchanged (8 mm). The agent **moved the labelled dowel hole 0.4 mm**. That was allowed, because the label only fixed the diameter, but for a dowel the position matters too. The app gave no warning that a labelled feature moved, beyond the small "RE-ATTACHED (MOVED)" tag.
- **Intent handling:** The response's `assumptions` contains "No critical features or locked parameters were present." That is contradicted by the label it was sent (`diameter_fixed`, tolerance 0.01). It kept the diameter, probably from the prose "why", but it did not recognise the label as a constraint.
- **Unrequested changes:** It also moved the second (right) hole 2.4 mm inward. That was needed for H-05.2 and is reasonable.
- **Shop limit:** The new 0.8 mm wall is well under the shop profile's MIN WALL of 1.5 mm, but it still passed.
- **Traceable to rule IDs?** Only in the API: `issue_ids` ["H-06.1@hole@…", "H-05.2@partial_hole@…", "H-05.1@part"] and `applied` [H-05.2, H-06.1, H-05.1]. The UI prose names only H-06.1. Cards, the machinist view and the before/after give no per-change rule mapping.

**AI #2: "Review with the validator agent" on part 2**
- Wall time was about 110 s. The UI showed "GPT-5 · 6 calls · 92.8k in · 13.8k out · $0.18 to generate" (19_p2_review_result.jpg).
- No code change, as expected.
- **W-02 promoted?** No. It is still a judgment item, reworded: "W-02 (assumption, no published source): agent review: Unsupported thin exterior wall: thickness 0.5 mm over a 25 mm height (aspect ≈ 50). Assumption-tier limit is height ≤ 10× thickness (here, 5 mm). Independent thickness cross-check confirms 0.5 mm…". The reasoning is good: an independent cross-check and an honest source tier. But it states a clear fail and still leaves it off the cards and out of the issue count.
- **Unexplained changes:** T-07.2 and M-01.1 were dropped from the judgment list. The `/api/review` response has no per-item decisions explaining why.
- Cost: $0.18 for no change to the actionable list.

## Issues

| Severity | Issue | Evidence | Suggested fix |
| --- | --- | --- | --- |
| Major | The AI's code diff isn't shown anywhere. The Current code panel clips lines, so the changed values are invisible. | 10_p1_fixall_result.png | Show the unified diff from `code_edit.diff` after each AI action, and let the code panel wrap or scroll. |
| Major | Designer issue cards and the AI result have no rule IDs. They appear only in the machinist view and the API. | 06_p1_check.png, 10_p1_fixall_result.png, 12_p1_machinist_before_fix_ruleids.png | Put the rule ID on each card, and list each change against its `issue_ids` / `applied` rules. |
| Major | Before / After "Rev A" is the sample sensor bracket, not the pasted part, so cost and issue deltas are wrong. | 06_p1_check.png, 10_p1_fixall_result.png, 19_p2_review_result.png | Set rev A to the first build of the pasted code. Also update the part title. |
| Major | The fix agent says "No critical features or locked parameters were present" despite a diameter_fixed label. | 10_p1_fixall_result.png (API `assumptions`) | Pass labels as hard constraints in the brief. Reject or flag a proposal whose assumptions contradict the labels. |
| Major | One label can't hold both "Diameter fixed" and "Position fixed" (radio buttons, each tagged CHECKED). The AI then moved my dowel hole without a warning. | 04_p1_label_form.png, 10_p1_fixall_result.png | Use checkboxes, or default to both for holes. Warn whenever a fix moves a labelled feature. |
| Major | The validator review doesn't promote W-02 (aspect 50 vs ≤ 10) to a finding and silently drops T-07.2 and M-01.1. | 16_p2_judgment_list.png, 20_p2_judgment_after_review.png | Promote confirmed fails to cards marked "assumption tier", and log each settled item with its decision and reason. |
| Major | The shop's MIN WALL of 1.5 mm is ignored. The 0.762 mm ruleset limit is used, and the AI fix to 0.8 mm passed. | 11_p1_machinist.png, 12_p1_machinist_before_fix_ruleids.png | Apply the shop min-wall override to W-01.1/H-06.1, or label the field as not used. |
| Major | The machinist view keeps no history after an AI fix: no record of changes or rules. | 11_p1_machinist.png | Add a change log: who or what changed which feature, and for which rule. |
| Major | No export of the report, diff or decisions. | (no button in any view) | Add a report.md/json download covering issues, AI diffs, usage and label checks. |
| Minor | "Part: absence out of range / Yours True / Shop limit —" can't be understood (H-05.1). | 06_p1_check.png | Show H-05.1 as "Partial hole present (best practice: avoid)". |
| Minor | Filler text: stray "Not stated", "Proposed = null", "(should): None". | 06_p1_check.png, 12_p1_machinist_before_fix_ruleids.png | Hide empty fields. |
| Minor | The review's visible summary is generic. | 19_p2_review_result.png | List what the review changed in the judgment list. |
| Cosmetic | The issues tile renders "3" + "2 high" so it reads "32 high" in text. "Max size 80 × 50 × 20" is carried over from the sample. | 06_p1_check.png | Separate the numbers. Derive max size from the part or ask for it. |

## What worked well
- Face picking on the model was easy, and the label form captures strictness, tolerance and "why" in one place.
- The label survived the rebuild and was re-attached to the moved face with a visible "RE-ATTACHED (MOVED)" tag.
- Fix-all was correct, minimal and fast (about 110 s, $0.08). It kept the diameter, explained the trade-off (0.8 mm for margin) and re-checked automatically.
- Token and cost reporting is clear, both per action and as a session total in the top bar.
- The machinist view's pre-fix flags are exactly what I want: rule ID, measured value, limit, margin and faces.
- The review's W-02 reasoning (independent cross-check, source tier stated) is the right kind of evidence. It just needs to reach the cards.
