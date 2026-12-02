# Usability test round 3: "Maya", product designer

cxu-gui-fixes @ 2f7eac3, 2026-12-01. Chrome (Playwright, headless, 1600 × 1000), AI on (OpenAI, GPT-5).

## Summary

"This time the agent changed only one number, showed me the diff and let me undo it. That's a big step. But it still moved the corner bolt holes I had locked, and its note says 'all other geometry unchanged'. Before that, I came back to the page, added one label, and four of my imported labels quietly jumped onto the wrong holes."

| Area | Round 3 (1–5) | Round 2 |
|---|---|---|
| Findability | 4 | 4 |
| Clarity of issues | 4 | 3 |
| AI fix usefulness | 3 | 3 |
| Trust in AI changes | 2 | 1 |
| Error handling | 2 | 2 |

## Task by task

**1. Load rev A and import settings.** I pasted `motor_mount_rev_a.py` and clicked Build. The part head now says "Custom part, 100 × 70 × 16 mm", and the max size is my part's own box, not the sensor bracket's. I imported `motor_mount-settings.json` with "↓ Import settings…". The preview is clear: brief, shop and "Labels: 15 of 15 selected", each row "EXACT MATCH → FACE n". ![import preview rev A](01_import_preview_rev_a.jpg)

**My own label.** I clicked the Face 5 row (a corner bolt hole) in "All labels", then "Select all like this". The header said "Face 5 + 3 more · the label goes on all 4", and the face already carried the demo's "Position fixed · PREFER" label ("the rail can be re-drilled"). I picked Position fixed, left it on Locked, and wrote "The frame rail is already drilled on 93.5 x 63.5 mm. These holes must not move." The badges now say "ENFORCED" and "NOTE ONLY", which I understood straight away. The app let me add a Locked label on top of the Prefer label for the same thing on the same face, with no question about which one counts. Also, "Clear selection (4)" covers the "Ghosted" button. ![select all like this](02_select_all_like_this.jpg)

**Labels scrambled after a reload.** I came back to the page (same browser, reload) and opened "Check & fix". In "Your intent", Face 5 (a bolt hole) now said "Datum: the plate sits on the frame rail here." Face 6 said "The motor face seats on the pocket floor", and Faces 7 and 17 said "Must line up with the NEMA 17 motor's M3 holes". The real datum face, the pocket floor and two motor-hole position labels had gone. No warning appeared. ![labels moved to the wrong faces](03_check_rev_a_labels_scrambled.jpg) Saved work shows why: the imported labels were I01–I15, and my four new labels after the reload were also given I01–I04. When the app rebuilt the part, it matched labels by id, so it put my bolt-hole targets onto the imported I01–I04. I think the label id counter restarts at 1 on every page load (`let nextId = 1` in `web/src/lib/useManuSense.js`). After that, the × on a label stopped working properly: 40 clicks still left 21 of 25 labels. My guess is the duplicate ids cause this. I started again in a fresh browser profile and did everything without a reload, so the AI test below uses the correct labels (I01–I19, all unique).

**2. Check part.** The banner is clear: "Not ready for the shop: 1 must-fix, 2 recommended" and "Fix the HIGH cards first". Above it is the grey line "Automatic checks only: not reviewed by the validator agent yet. Review below to unlock the designer agent's fixes." Each card has a rule chip ("H-06.1 · MUST", "F-02.2 · RECOMMENDED"), "Yours 0.5 mm / Shop limit >= 1 mm" and "Where 4 places, e.g. (-46.8, -31.8, 8) mm". The corner cards are grouped under "SAME FEATURE, ALSO" with "To pass this rule: corner radius ≥ 2 mm (the shop's tool is R1.5 mm)". Now I know which number to change: POCKET_CORNER_R to 2, and SENSOR_D to 4. The HIGH bolt-hole card gives no mm target for the hole position (for example "BOLT_EDGE ≥ 3.75"), but "0.5 vs ≥ 1 mm" is enough to work it out. ![check rev A](03_check_rev_a_labels_scrambled.jpg)

**Ghosted view and glossary.** "Ghosted" makes the plate see-through and shows the four red bolt-hole bores all the way down. That helped me see they're through holes at the very edge. ![ghosted](04_ghosted.jpg) The glossary is plain and helpful (corner radius, × hole diameter, setup/clamp). One entry is out of date: "Checked / note: a 'checked' label…", while the label form now says "enforced / note only". ![glossary](05_glossary.jpg)

**3. AI action 1: Review with the validator agent.** A popup appeared: "Hang tight: the validator agent is reviewing the results… Running for 0:20. You can close this popup". It's clear and honest. ![review popup](06_review_popup.jpg) It finished in about 103 s. The line now reads "Reviewed by the validator agent at 20:31", each card has its own "Ask the agent to fix this" button, and "Fix all" and "Review again" appeared. Cost: "GPT-5 · 3 calls · 47.5k in · 12.5k out · $0.14". The review changed nothing I could see on the cards. In particular, ISS-001 (the bolt holes I had just locked) still had an enabled fix button. Nothing said "your locked label limits this fix". ![reviewed](07_reviewed.jpg)

**AI action 2: "Ask the agent to fix this" on ISS-001 (bolt hole wall).** I closed the popup after 30 s. The run finished in about 74 s, at "GPT-5 · 7 calls · 80.6k in · 8.2k out · $0.10". ![after fix](08_after_fix.jpg)
- **Only that card?** Yes. The diff panel shows exactly one line changed: `BOLT_EDGE = 3.25` → `3.75`. Pocket, sensor hole and everything else are untouched. Round 2 changed 5 parameters, so this is much better. The other two cards are still open.
- **Did it respect my Locked labels?** No. All four bolt holes moved 0.5 mm inward. In "Your intent", my four "Position fixed · LOCKED · The frame rail is already drilled… must not move" labels now read "RE-ATTACHED (MOVED)" in small orange text, as do the four Prefer ones. The datum, pocket floor, motor holes and sensor hole stayed "same". The agent's text says "Entrypoint and all other geometry unchanged" and "aligns with note that the rail can be re-drilled if needed". It followed the Prefer label and ignored my Locked label on the same holes. The app didn't block the change or warn me. The verdict went from "Not ready" to "Makeable: 2 recommendations" in yellow, with no mention of a broken lock. ![diff and moved labels](09_diff_and_moved_labels.jpg)
- **The diff panel itself** is good: "AI-1: the agent changed your code (ISS-001 …). Check the change before you rely on it: it can move or resize features you didn't ask about." It shows red/green lines and an "Undo this change" button. The status text above it is still one long green paragraph and ends with "Left 14 items as they were", which is better than round 2's 16 "Left alone" lines.
- **Before / After:** Rev A $20.03 vs current $20.03, open issues 3 → 2, "Fixed since rev A: Hole: material to wall too small". ![before after fix](10_before_after_fix.jpg)
- **After the fix the review is gone.** The panel says "Automatic checks only" again and the fix buttons are hidden, so a second fix would cost another review. The cards were also renumbered: the old ISS-002 is now ISS-001.

**Machinist view.** The machinist screen has a new "Changes by the designer agent · 1" panel: "AI-1 ISS-001 · Hole: material to wall too small (4 places)", then the agent's text "…update the constant BOLT_EDGE from 3.25 to 3.75… Entrypoint and all other geometry unchanged." It leaves out the trade-off sentence about the hole span shrinking from 93.5 × 63.5 to 92.5 × 62.5 mm. A machinist reading it would not know that a Locked bolt pattern moved. The flags panel shows 2 flags and nothing about the lock. In the metrics row, the tools tile runs into the price ("Ø5.5$20.03"). ![machinist](11_machinist.jpg) ![machinist changes](12_machinist_changes.jpg)

**Undo.** "Undo this change" worked: the code is byte-for-byte rev A again, the price is $20.03, 3 open issues, and the validator review came back with its fix buttons, which is nice. The bolt-hole labels still say "RE-ATTACHED (MOVED)" after the undo, though the holes are back where they were. ![after undo](13_after_undo.jpg)

**4. Rev B: pasted.** I pasted `motor_mount_rev_b.py` and clicked Build. A paste over the whole editor counts as a new part, so all my labels were cleared ("0 labels"). Importing the settings again gave a clear preview: "Labels: 10 of 15 selected", the motor holes and pocket floor "EXACT MATCH", the four frame bolts "MOVED 6.7 MM" (unticked), the sensor hole "SAME PLACE, RESIZED", and the datum (bottom face) "MOVED 0.1 MM", unticked. A whole flat bottom face "moving 0.1 mm" makes no sense to me. It only moved because the bolt holes in it moved. ![import preview rev B](14_import_preview_rev_b.jpg) Check part: "Ready for the shop", price $18.78. Before/After said "Nothing to compare yet", so I couldn't see the price change or "Fixed since rev A". ![rev B pasted: nothing to compare](15_rev_b_pasted_nothing_to_compare.jpg)

**Rev B: typed as an edit.** I reloaded rev A, imported the settings, and replaced the code by typing (an edit, not a paste). This time the labels re-attached on their own (frame bolts and datum "moved", sensor hole "reshaped"). Before/After showed Rev A $20.03 → $18.78 (−$1.25), open issues 3 → 0, and "Fixed since rev A: Hole: material to wall too small · Internal vertical corner: corner radius too small · Hole: hole depth / hole diameter too large". That's exactly what I wanted, but I only got it by knowing the paste/edit trick. ![rev B typed: before/after](16_rev_b_typed_before_after.jpg)

**5. Export.** "↑ Export settings" downloads `custom-part-settings.json`, a generic name. The "report (Markdown)" for rev B has a good price table with "Not included", the code, and the labels. I wouldn't send it to a shop as-is:
- The verdict line reads "no issues against this shop profile (validator: blocked_on_user)", which contradicts itself.
- "Design intent" is raw ids: "face 19: position_fixed (locked): …".
- The "Needs a person" list is rule-code jargon ("E-02: review-only … no data field for callout sharp_edge_callout", "S-03: … set shop_profile.stock_sizes_mm").
- It doesn't say the 4 frame-bolt labels and the datum label were left out after the import.

## Issues

| Severity | Issue | Where | Evidence | Suggested fix |
|---|---|---|---|---|
| Blocker | After a page reload, new labels get ids that are already in use (I01…). On the next rebuild, labels with the same id get the same target: the datum, pocket floor and two motor-hole labels were silently moved onto the bolt holes, with their reasons. After that, × no longer removed labels reliably. | Step 1 labels, saved work; `web/src/lib/useManuSense.js` (`let nextId = 1`, re-attach by `res.matches[it.id]`) | 03_check_rev_a_labels_scrambled.jpg, 04_ghosted.jpg | On loading saved work (and on import), set the counter past the highest existing id. Reject duplicate ids on load. |
| Blocker | The single-card fix moved 4 holes labelled Position fixed · LOCKED (BOLT_EDGE 3.25 → 3.75) with no block or warning. The agent followed the Prefer label on the same faces and wrote "all other geometry unchanged". The verdict became "Makeable". | Check & fix, agent fix | 08_after_fix.jpg, 09_diff_and_moved_labels.jpg | When labels disagree, the strictest one wins. Disable the fix button ("Blocked by your locked label") or reject candidates that move a Locked face. If a Locked label ends up "moved", show a red banner and don't show a Makeable/Ready verdict. |
| Major | The app accepts a Locked and a Prefer label for the same property on the same face, with no conflict warning. | Label form | 02_select_all_like_this.jpg | Offer "Replace the Prefer label?" or update the existing label instead of adding a second. |
| Major | The machinist's "Changes by the designer agent" leaves out the trade-off (bolt span 93.5 × 63.5 → 92.5 × 62.5) and doesn't say that Locked labels moved. | Machinist screen | 12_machinist_changes.jpg, 11_machinist.jpg | List the moved or resized labelled features per AI change, with a red "Locked feature moved" chip. |
| Major | Pasting rev B starts a new part: labels cleared, and Before/After says "Nothing to compare yet". The price change and "Fixed since rev A" show only if you type the edit. The demo README says to paste. | Step 1 paste, Before/After | 15_rev_b_pasted_nothing_to_compare.jpg, 16_rev_b_typed_before_after.jpg | Ask on paste: "New part, or a new revision of Custom part?" |
| Minor | After a fix, the validator review is dropped, so fixing a second card costs another review. Cards are renumbered (ISS-002 becomes ISS-001). | Check & fix | 08_after_fix.jpg | Say "Review needed again for this version (about $0.14)" next to the button. Keep card ids stable across versions. |
| Minor | The review didn't flag that the HIGH card conflicts with a Locked label. Its fix button stayed enabled. | Check & fix | 07_reviewed.jpg | Show the label conflict on the card after review. |
| Minor | Import on rev B shows the bottom datum face as "MOVED 0.1 MM" and leaves it out. | Import settings | 14_import_preview_rev_b.jpg | Treat a large plane whose normal and offset are unchanged as the same face. |
| Minor | After Undo, the labels still say "RE-ATTACHED (MOVED)". | Your intent | 13_after_undo.jpg | Re-match against rev A geometry after an undo. |
| Minor | The exported report says "no issues … (validator: blocked_on_user)". The design intent is raw ids ("face 19: position_fixed (locked)"), and "Needs a person" is rule-code jargon. | report (Markdown) | (text of the export, described above) | Use plain words, as the GUI cards do. Drop internal status names. |
| Minor | The Glossary still explains "Checked / note", while the form now says "enforced / note only". | Glossary | 05_glossary.jpg | Update the entry. |
| Cosmetic | "Clear selection (4)" covers the "Ghosted" button. The machinist's tools tile runs into the price ("Ø5.5$20.03"). | Step 1 model; Machinist metrics | 02_select_all_like_this.jpg, 11_machinist.jpg | Wrap or reflow the toolbar. Truncate the tools list. |
| Cosmetic | A pasted part is named "Custom part" and exports as `custom-part-settings.json`. "Profile updated by the machinist" appears after I only imported settings. | Part head, export, Current code | 08_after_fix.jpg | Take the name from the code's first comment or the settings file. Say "shop from imported settings". |

## Fixed since round 2

- **Single-card fix touches only that card:** fixed. One line changed (BOLT_EDGE). Round 2 changed 5 parameters. (09)
- **No diff, no undo:** fixed. There is a red/green diff, "Undo this change" restores the exact code, and the review comes back too. (09, 13)
- **Pasted code keeps the sample's identity (title, max size, rev A):** fixed. "Custom part", max size 100 × 70 × 16, rev A = my paste. (03)
- **"CHECKED"/"NOTE" badges looked like ticks:** fixed in the form ("ENFORCED"/"NOTE ONLY"). The Glossary is behind. (02, 05)
- **"Building part…" while the agent works:** replaced by a clear progress popup with a timer that can be closed. (06)
- **Long "Left alone: F-04@…" lists:** now "Left 14 items as they were". (09)
- **Judgment items in jargon:** fixed in the GUI ("7 things the checker can't judge", in plain words). Still jargon in the Markdown export.
- **Label colour on the check model:** the labelled holes show the light-blue ring after the fix. Before it, the red issue colour wins. (08)

## Still broken from earlier rounds

- **Locked feature moved by the agent (round 2 Blocker, A1/#3):** still broken. Locked bolt holes moved 0.5 mm. The agent claimed nothing else changed, and the result became "Makeable" with no warning. (08, 09)
- **"Ready/Makeable" felt false:** still true after an AI change that breaks a lock. The rev B "Ready for the shop" is honest.
- **Machinist isn't told that a locked feature moved:** still broken. There is now a change log, but it says nothing about the lock. (12)

## What worked well

- The verdict banner, the "Automatic checks only" line, rule chips, "SAME FEATURE, ALSO" grouping and "To pass this rule: corner radius ≥ 2 mm" told me which numbers to change for two of the three cards.
- Import settings has a clear preview, with match status per label and moved matches unticked by default.
- "Select all like this" put one label on all four holes in one step.
- The Ghosted view helped me understand the through holes.
- Review first, then fix is clear. The popup explains the wait honestly (the review took 103 s, the fix 74 s).
- The fix is minimal and explained, with a diff, a warning to check it, and a working Undo.
- Before/After (when you type the edit) shows −$1.25 and lists the fixed cards by name.

AI actions used: (1) "Review with the validator agent": about 103 s, GPT-5, 3 calls, 47.5k in, 12.5k out, $0.14. (2) "Ask the agent to fix this" on ISS-001: about 74 s, GPT-5, 7 calls, 80.6k in, 8.2k out, $0.10. Top bar: "AI $0.25 · 2 runs · 148.9k tok".
