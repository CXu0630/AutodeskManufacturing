---
description: Run the CNC DFM validate loop on a ValidationRequest - the dfm-validator subagent each iteration, plus the scripted generator stub when a generator script is given - with the stop conditions in docs/validator.md.
argument-hint: <request.yaml> [generator-script.yaml]
---

Run the DFM validation loop.

- Request: `$0`
- Generator script (optional, tests only): `$1`

Loop, starting with the request above:

1. Delegate one iteration to the **dfm-validator** subagent: "Validate one iteration of `<request>`." Do not run the
   validator's steps yourself, and do not pass it any generator reasoning.
2. Read `validator/runs/<request_id>/iter-<n>/report.json` and, from iteration 2, `diff.json`.
3. **Stop** if any of these holds, and say which:
   - `verdict` is `pass` or `pass_with_advisories`;
   - `verdict` is `blocked_on_user` (only user items remain);
   - `diff.critical_regressions` is not empty;
   - `diff.no_progress` is true (the same issues twice in a row);
   - the iteration has reached the request's `options.max_iterations` (default 3);
   - no generator script was given (`$1` is empty): one iteration only; hand the brief path to the user.
4. Otherwise delegate to the **cad-generator-stub** subagent with the current request, its brief and the script `$1`,
   and continue the loop with the request it writes.

Finish with a table of iterations (verdict; blocking / major / minor counts; resolved / persisting / new), the stop
reason, the numbered user items from the last report, and the paths of the last `report.md` and `brief.json`.
