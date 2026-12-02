# Usability tests round 3: after the fixes

The same four persona agents as [round 1](../round1/README.md) and [round 2](../round2/README.md), on `cxu-gui-fixes` @ 2f7eac3, 2026-12-01: everything fixed since round 2, the shop-quote tooling (C5), and the review-then-fix pipeline. AI on (OpenAI GPT-5, the tester's own key). Each tester had 2 paid AI actions. Reports with screenshots as evidence: [Maya](maya/report.md) (designer), [Dale](dale/report.md) (job-shop lead), [Priya](priya/report.md) (student), [Rafael](rafael/report.md) (DFM engineer).

**Summary:** most of what rounds 1 and 2 complained about is fixed. The checks catch bad geometry, and cards say where, what rule and what number. The shop form drives the flags and the price, and quotes behave like a shop's. AI changes are minimal, shown as a diff and undoable. What's left is about **trust in the AI and in "makeable"**:
- Labels still aren't enforced.
- Two of four AI fixes produced parts the shop can't make, or that no longer fit their purpose, and the app called them improvements.
- The validator agent's review changes things without saying what.
- "Can't make with this shop's tools" shows only in the quote, under a banner that says "Makeable".

## Scores (1–5, round 2 in brackets)

| Maya | Dale | Priya | Rafael |
| --- | --- | --- | --- |
| findability 4 (4), clarity 4 (3), AI usefulness 3 (3), **trust in AI 2 (1)**, errors 2 (2) | AI shop sense 1 (1), flags 2 (2), **price 3 (1)**, workflow 4 (3), trust in AI 2 (1) | onboarding 4 (4), understanding 3 (2), AI as learning 3 (3), actionable 4 (3), **trust in AI 4 (2)** | **traceability 4 (2)**, intent 2 (3), correctness 3 (4), review 2 (2), **export 3 (1)** |

Rafael's intent and correctness scores are lower because he tested them harder this round (a hand edit against labels, a fix checked against the tool library), not because they got worse.

## AI actions

| Who | Action | Part | Time | Cost | Result |
| --- | --- | --- | --- | --- | --- |
| Maya | Review | demo rev A | 103 s | $0.14 | No visible change on the cards |
| Maya | Fix one card (bolt-hole wall) | demo rev A | 74 s | $0.10 | One line (`BOLT_EDGE` 3.25 → 3.75), but it **moved 4 holes labelled Locked**, following a Prefer label on the same faces; verdict "Makeable" |
| Dale | Review | 03 deep slot | 144 s | $0.14 | **Silently removed the depth flags** (F-04, F-07, P-01.2), kept only the draft card |
| Dale | Fix all | 03 deep slot | 183 s | $0.22 | `extrude(45, taper=3)` **narrows upward**: 3.3 mm opening over a wider slot (a dovetail, undercut). Shown as fixed and $7.12 cheaper |
| Priya | Review | her plate | 221 s | $0.16 | List 9 → 6 items, nothing says which |
| Priya | Fix one card (pin hole) | her plate | 82 s | $0.07 | One line (`PIN_D` 1 → 3): **a Ø1 locating-pin hole became Ø3**, the card's other option (blind ≤ 4 mm) not offered; Undo worked |
| Rafael | Review | 01 sharp corners | 103 s | $0.10 | Cards unchanged; list 7 → 6, raw list 11 → 8 |
| Rafael | Fix all | 01 sharp corners | 120 s | $0.25 | R0.8 corners: clears the rules, but **below the shop's smallest cutter (Ø3)**; verdict "Makeable", price unchanged |

8 actions, about $1.18. Reviews 103–221 s, fixes 74–183 s. Every fix changed only the code it targeted (round 2's scope problem is gone), and every diff and Undo worked.

## Findings

### Blockers

| # | Issue | Who | Owner |
| --- | --- | --- | --- |
| R3-1 | **Labels aren't enforced.** The agent moved Locked holes (it followed a Prefer label on the same faces); hand edits that break a ±0.01 diameter or a Locked datum give no card. The UI promises the opposite: the form tags properties "enforced · measured after every change", and step 1 says "Fixes will respect these labels". The JSON export even replaces the labelled nominal with the violated size | Maya, Rafael, Priya | GUI (Quill's lock check: compare each label with its rev A fingerprint, HIGH card, block "Ready"); until then, change the wording |
| R3-2 | **AI fixes that change what the part is, or can't be made, are accepted and rewarded.** Wrong-way taper (dovetail), R0.8 below the smallest cutter, a Ø1 pin hole made Ø3. Each shown as fixed, two as cheaper | Dale, Rafael, Priya | Designer (Vesper) + GUI: reject a candidate that adds an undercut, a "not priced" item or a new can't-make; ask before resizing a labelled or purpose-named feature |
| R3-3 | **The validator agent's review is opaque and can remove real findings.** It dropped the deep slot's depth flags without a word; elsewhere lists shrink and cards don't change. Testers paid $0.10–0.16 and couldn't see what they got | All 4 | Validator (Zephyr) + GUI: show a review log: per item kept, settled, promoted or dismissed, with the reason; never dismiss a card the quote says can't be made |
| R3-4 | **Labels scramble after a reload.** New labels reuse ids already taken (`let nextId = 1` in `web/src/lib/useManuSense.js` restarts on load), and re-attaching by id moves other labels' targets onto the new faces, silently | Maya | GUI (ours): start the counter past the highest saved id; reject duplicate ids on load |

### Major

| # | Issue | Who | Owner |
| --- | --- | --- | --- |
| R3-5 | **Can't-make findings live only in the quote.** "No end mill reaches 45 mm", "no tool makes the Ø2 hole", corners tighter than the smallest cutter: red in the quote, but the cards are MEDIUM or absent and the banner says "Makeable" | Dale, Rafael | GUI + cost (ours): turn each quote tooling finding into a HIGH card and drive the verdict from it |
| R3-6 | **Severity and false flags:** T-slot's HIGH corner card above a MEDIUM undercut; coaxial blind holes as one 40 mm hole (09); F-07 on a rib and a shaft; two bodies give "pocket removed" and a corner HIGH; a part in metres still gets 6 feature cards and a price; turned shaft "Makeable" | Dale, Rafael, Priya | Validator (Zephyr) for rules; GUI: when a PART card fires, hide feature cards and the price |
| R3-7 | **Revisions and settings:** pasting rev B starts a new part (no Before/After); the bottom datum "moved 0.1 mm" and is left out on import (centroid shift); nothing says labels were dropped; Locked and Prefer labels can sit on the same face; identical labels can be added twice; labels stay "MOVED" after Undo | Maya, Rafael, Priya | GUI (ours) |
| R3-8 | **Targets:** a sharp corner (R0) gets no "To pass" mm target, and fixing to the first limit uncovers another (F-02.2); sibling targets contradict (Ø ≥ 1.5 vs ≥ 3); impossible targets (R11.25 in an 8 mm slot); the quote drills Ø3.4 with a Ø3.3 drill | Priya, Dale | GUI + cost (ours) |
| R3-9 | **The machinist's AI log** has only the agent's prose (which was wrong for the taper and left out the moved locks): no dimensions, diff or price change | Dale, Maya | GUI |
| R3-10 | **The Markdown export isn't a supplier package:** no coordinates or ISS numbers, intent as raw ids, the raw "needs a person" list, "(validator: blocked_on_user)" next to "no issues", no review status, no diff | Rafael, Maya | GUI (ours) |

### Minor and cosmetic
The Glossary still says "checked / note". "Clear selection (4)" covers the Ghosted button. The machinist tools tile runs into the price. "(-0.0, …)" coordinates. W-01.3 shows a "—" limit at exactly the min wall. Picking a shared profile overwrites the Custom form's machine name. Opening a hand-off file replaces the receiver's shop, and the machinist screen has no Open file. Pasted parts are named "Custom part". The review time has no zone. The step-1 hint says only `part` works (`result` does too). The code panel cuts lines off. A fixed card's number changes after a fix, and a second fix needs another paid review with no cost shown up front.

## Fixed since round 2 (confirmed by the testers)
- **AI scope and traceability:** single-card fixes touch only that card; diff, Undo (restores the code and the review), Before/After "Fixed since rev A", a machinist change log, and a closable progress popup with a timer.
- **Review before fix:** enforced. No fix buttons until "Reviewed by the validator agent at HH:MM".
- **Cards:**
  - verdict banner;
  - rule ID with MUST/RECOMMENDED;
  - "Where" in mm and "To pass this rule" targets;
  - one card per feature;
  - unconfirmed W-02 promoted;
  - plain "can't judge" list split from the shop list;
  - line numbers on build errors;
  - Glossary.
- **Whole-part checks:** separate solids, invalid solid, metres, oversize. No more $0.00.
- **Shop and price:** the Custom form's tools with reach, drills, limits and rates change flags and price, and Save re-checks. Shared profiles show their tools. Qty 1 vs 10 behaves like a shop. The breakdown lists programming, setup, tools and what's not in the price. No more Ø20 through an 8 mm neck or Ø32 in an R3 pocket.
- **Workflow:**
  - verdicts per card, including "OK if they change…";
  - the JSON hand-off round-trips everything;
  - "Select all like this" and shift-click labels;
  - settings import with a match preview;
  - a pasted or opened part is its own rev A.

## What worked best
The verdict banner plus "To pass this rule" let Priya fix her pocket alone. Dale found the quote breakdown reads like a real quote sheet and the shop setup is "how I'd want to set up a shop". All four found the review-then-fix flow and the Undo clear, and Maya used the Ghosted view to understand through-holes.

## Fixed after round 3 (ours)
- **R3-4:** label ids stay unique after a reload or an import; saved duplicates are renumbered.
- **R3-1 (wording only):** the UI no longer promises enforcement. Properties are "measurable" / "note only", and step 1 says "They aren't enforced yet: check the part after a fix". Enforcement is still Quill's.
- **R3-5:** what the shop's tools can't do (no tool reaches, opening too narrow, hole too small, corners tighter than the smallest cutter) is a HIGH card that drives the verdict.
- **R3-2 (GUI half):** a guard rejects an agent change that adds a can't-make finding (undercut, out of reach, tooling, whole-part). Dale's dovetail would now be rejected. Not caught: a change to a feature's purpose (Ø1 pin → Ø3), and a change that makes features unrecognisable.
- **R3-6 (GUI half):** a part that isn't one valid solid in mm shows only its whole-part cards and no price.
- **R3-7:**
  - planes match by offset, so the datum isn't "moved" by holes moving in it;
  - labels left behind by an import are named on both steps;
  - a paste asks "new revision or new part?";
  - a same-face, same-property label replaces the old one (no Locked + Prefer, no duplicates);
  - Undo restores the labels.
- **R3-8:**
  - one corner target that clears every limit and the shop's smallest cutter, also at R0;
  - sibling targets combined (Priya's hole now "diameter ≥ 3 mm");
  - any hole without its exact drill is opened out (no more Ø3.3 for Ø3.4).
- **R3-9:** the machinist's AI log shows the numbers changed, the code diff on request, and Locked labels that moved.
- **R3-10:** the Markdown export has a plain verdict, review status, ISS ids, locations, targets, labels in words with positions, the import note, the AI diff, and the plain can't-judge and shop-missing lists.
- **Minor:**
  - Glossary;
  - toolbar overlap;
  - tools tile wrap;
  - "-0.0";
  - review time with its zone;
  - `part` or `result` hint;
  - a cost and time hint before AI buttons;
  - "needs its own review" after a fix;
  - W-01.3's limit in words;
  - the Custom form keeps its machine name;
  - the hand-off asks before replacing the shop;
  - Open file on the Machinist screen;
  - pasted parts named from their first comment;
  - "shop imported from <file>".

Not done: impossible "To pass" targets (R11.25 in an 8 mm slot; needs the feature's width), and the code panel cutting long lines.

## Suggested next steps
With Quill, Vesper and Zephyr:
- R3-1: lock enforcement.
- R3-2: the agent itself: don't change a feature's purpose, and don't make features unrecognisable.
- R3-3: review log and no silent dismissals.
- R3-6: severity, coaxial holes, F-07.
