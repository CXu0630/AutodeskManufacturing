# Usability tests

Persona agents (designer Maya, job-shop lead Dale, student Priya, DFM engineer Rafael) driving the Manu-Sense GUI in Chrome, 2026-12-01.

| Folder | What |
| --- | --- |
| [`round1/`](round1/README.md) | Round 1: ranked issues with owners (numbered #1–#10, C1–C6, U1–U13), per-persona reports, screenshots |
| [`round2/`](round2/README.md) | Round 2, with AI fixes on: findings A1–A8, per-persona reports with screenshots as evidence |
| [`round3/`](round3/README.md) | Round 3, after the fixes (review-then-fix pipeline, shop-quote tooling): findings R3-1–R3-10, per-persona reports with screenshots |
| [`test-parts/`](test-parts/README.md) | Ten parts with intentional defects: the regression set |
| [`demo/`](demo/README.md) | The demo part (motor mount rev A/B) and importable settings |

## Status after fixes

Fixed on `cxu-gui-fixes` (with GG's `gwen/stale-check-fix`), regression: `manusense-gui/click_through.py`:
- **Fixed:** round 1 #1, #2 (GUI-side whole-part cards), #4, #6, #7, #9, #10; C1, C2, C3, C6; U1, U2 (location, mm targets, ratio units), U3 (same-face cards), U4, U5, U6, U7, U8, U9 (export, reload, JSON hand-off), U10, U11, U12 (file upload, line numbers, shortcuts), U13. Round 2: A3 (GUI half), A4, A5, A7; "OK if they change…" verdict; shared profiles show their tools.
- **Round 3** found new problems; most of ours are fixed: see [`round3/README.md`](round3/README.md#fixed-after-round-3-ours).
- **Open:**
  - #3/A1 locks: Quill's lock check.
  - Validator (Zephyr): #5 severity, #8 coaxial holes, A6 review, the tool-reach flag.
  - Designer (Vesper): A2, A3's agent half, A8.
  - Ours, needing rate and geometry decisions: C4 (undercuts and turned parts flagged, not priced) and C5 (tool choice).
  - Not planned: batch input, a server-side multi-user hand-off.
