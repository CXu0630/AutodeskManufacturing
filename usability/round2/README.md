# Usability tests round 2: AI fixes on

The same four persona agents as [round 1](../round1/README.md), on `pcw-zephyr` @ 990f5ed, 2026-12-01, with the designer agent and validator review enabled (OpenAI `gpt-5`). Limits: at most 3 parts and 2 AI actions each. Reports with screenshots as evidence: [Maya](maya/report.md) (designer), [Dale](dale/report.md) (job-shop lead), [Priya](priya/report.md) (student), [Rafael](rafael/report.md) (DFM engineer).

**Summary:** when the agent's change is small and on target, it is good, and its explanation is the most useful text in the app. But it ignores intent labels, changes what the part is in order to pass rules, its scope is unpredictable, and there's no diff or undo. Nobody would trust it unsupervised.

## AI actions

| Who | Action | Part | Time | Cost | What changed | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| Maya | Fix one card (hole to edge) | demo motor mount, a bolt hole labelled **Position fixed, Locked** | 175 s | $0.18 | `BOLT_EDGE` 3.25→3.6 (the locked bolt pattern moves 0.7 mm), and also `POCKET_DEPTH` 8→6, `POCKET_CORNER_R` 0.5→2, `SENSOR_D` 2→4 | 0 issues; agent: "No locked parameters exist"; no warning ([12](maya/12_ai_result_full.jpg)) |
| Maya | Fix all | 01_sharp_corners | 90 s | $0.20 | Corners R0.8, size, position and depth kept | 7 → 2 advisories. Good |
| Dale | Fix all | 03_deep_narrow_pocket | 93 s | $0.08 | Slot depth 45 → 6 mm (the comment still says 45) | "Ready for the shop": fixed by changing what the part is |
| Dale | Validator review | 08_undercut | ~640 s | not shown | – | Failed: "no accepted review within 30 turns", shown in green |
| Priya | Fix one card (pocket depth/radius) | her own plate | 278 s | $0.30 (694k tokens in) | R2 pocket corners, **and the pocket moved 15 mm**, not mentioned | 0 issues; explanation taught her the rule |
| Priya | Fix all | demo motor mount | 109 s | $0.12 | `BOLT_EDGE` 3.25→4.0 only | 1 of 6 fixed; agent: "Model has no exposed parameters" |
| Rafael | Fix all | 05_hole_near_edge, the hole labelled **Diameter fixed ±0.01** | 110 s | $0.08 | Both holes moved (0.4 and 2.4 mm), diameter kept | 0 issues; agent: "No critical features or locked parameters were present" |
| Rafael | Validator review | 02_thin_wall | 110 s | $0.18 | – | W-02 (50:1 wall) argued well but left in the person list; 2 items dropped without a reason |

8 actions, about $1.14 shown, 1.5–11 min each.

## Findings on the AI

| # | Issue | Who | Owner |
| --- | --- | --- | --- |
| A1 | **Intent labels don't reach the agent.** Locked and toleranced features moved; the agent states there are no locks. The only sign is a small "RE-ATTACHED (MOVED)" tag, and the part still shows "Ready for the shop" | Maya, Rafael | GUI backend / designer (Quill's planned post-fix lock check) |
| A2 | **Changes the part's function to pass rules** without asking: slot depth 45 → 6, pocket moved 15 mm, pocket depth 8 → 6 | Dale, Priya, Maya | Designer |
| A3 | **Scope is unpredictable.** A single-card fix rewrites four parameters (also in our dry run); fix-all fixed 1 of 6 and said the model had no parameters | Maya, Priya | Designer + `backend/designer.py:56` (reported to Vesper) |
| A4 | **No diff, accept or undo.** The edit is applied at once, and the code panel cuts off the changed values | 4 | GUI |
| A5 | **Explanations are buried** under lists of internal IDs ("Left alone: F-04@internal_vertical_corner@23,23,4" ×16); "Addressed 3 flags" when 7 were shown | Maya, Priya | GUI |
| A6 | **Validator review is unreliable:** an 11-minute failure shown as success, no cost; doesn't promote low-confidence fails to cards; drops items silently | Dale, Rafael | Validator review |
| A7 | **The machinist sees no record of AI changes** ("Nothing to review") and can't object to them | Dale, Rafael | GUI |
| A8 | **Cost and time vary 4×** ($0.08–0.30, 1.5–4.5 min per fix); one fix used 694k input tokens | Priya | Designer |

**What worked:** the fix button names the selected card; the in-progress state is clear and its time estimate honest; the token and cost line; the automatic re-check; focused fixes with clear reasoning (R0.8 corners, the R2 explanation, the bolt-edge margin).

## Still open from round 1

Hit again by all four: the pasted part keeps the sample's title, max size and rev A baseline (Before/After compares against the sensor bracket); confusing "CHECKED" tags on labels; developer text in the person-judgment list; garbled cards ("absence … Yours True", "Proposed = null", "Yours —"); no export. Dale: no tool-reach flag on the 45 mm slot, the undercut ranked last, prices unchanged after removing 39 mm of cutting, a Ø20 tool listed for an 8 mm opening. Rafael: the shop's 1.5 mm min wall isn't applied.

## Scores (1–5)

| Maya | Dale | Priya | Rafael |
| --- | --- | --- | --- |
| findability 4, issues 3, AI usefulness 3, **trust in AI 1**, errors 2 | AI shop sense 1, flags 2, price 1, workflow 3, **trust in AI 1** | onboarding 4, issues 2, AI as learning aid 3, actionable 3, **trust in AI 2** | traceability 2, intent enforcement 3, correctness 4, review usefulness 2, export 1 |
