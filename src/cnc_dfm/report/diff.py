"""`cnc-dfm diff`: two report.json → resolved / persisting / new issues, critical regressions, ambiguities.

Fingerprints are `rule@cf_id`, `rule@part` or `rule@type@x,y,z` (snapped to the grid, D-28). An issue whose exact
fingerprint is gone but has exactly one same-rule, same-type match one grid cell away counts as persisting (the
feature moved a little); two or more such matches are listed as ambiguities instead of guessed.
"""

import math

DEFAULT_TOLERANCE_MM = 0.01  # locked parameter with no stated tolerance (D-47)


def _parse(fp):
    parts = fp.split("@")
    if len(parts) == 3:
        return parts[0], parts[1], tuple(float(x) for x in parts[2].split(","))
    return parts[0], parts[1], None


def _near(a, b, grid):
    return all(abs(x - y) <= grid + 1e-9 for x, y in zip(a, b))


def _tolerance(cf_tolerances, parameter):
    for t in cf_tolerances:
        if t["parameter"] == parameter and "upper" in t:
            return (t["upper"] - t["lower"]) / 2
    return DEFAULT_TOLERANCE_MM


def _changed(prev, cur, tol):
    if isinstance(prev, list) and isinstance(cur, list):
        return math.dist(prev, cur) > tol
    if isinstance(prev, (int, float)) and isinstance(cur, (int, float)):
        return abs(prev - cur) > tol
    return prev != cur


def diff(previous: dict, current: dict, grid: float = 1.0, tolerances=None) -> dict:
    """tolerances: cf_id -> critical-feature tolerances list (from the request)."""
    tolerances = tolerances or {}
    prev_ids = sorted({i["issue_id"] for i in previous["issues"]})
    cur_ids = sorted({i["issue_id"] for i in current["issues"]})
    persisting = sorted(set(prev_ids) & set(cur_ids))
    unmatched_prev = [p for p in prev_ids if p not in persisting]
    unmatched_cur = [c for c in cur_ids if c not in persisting]
    ambiguities = []
    for p in list(unmatched_prev):
        rule, kind, at = _parse(p)
        if at is None:
            continue
        near = [
            c
            for c in unmatched_cur
            if _parse(c)[:2] == (rule, kind) and _parse(c)[2] and _near(at, _parse(c)[2], grid)
        ]
        if len(near) == 1:
            persisting.append(near[0])
            unmatched_prev.remove(p)
            unmatched_cur.remove(near[0])
        elif len(near) > 1:
            ambiguities.append(
                {
                    "previous_issue_id": p,
                    "candidates": near,
                    "reason": f"{len(near)} {rule} issues on a {kind} within one {grid} mm grid cell",
                }
            )
    regressions = []
    prev_cf = {c["cf_id"]: c for c in previous.get("critical_features", [])}
    for c in current.get("critical_features", []):
        p = prev_cf.get(c["cf_id"])
        if not p or p["binding"] != "bound":
            continue
        if c["binding"] != "bound":
            regressions.append(
                {
                    "cf_id": c["cf_id"],
                    "kind": "binding_lost",
                    "parameter": None,
                    "previous": p["feature_id"],
                    "current": None,
                    "tolerance": None,
                }
            )
            continue
        for param, before in sorted(p.get("locked_values", {}).items()):
            after = c.get("locked_values", {}).get(param)
            tol = _tolerance(tolerances.get(c["cf_id"], []), param)
            if after is None or _changed(before, after, tol):
                regressions.append(
                    {
                        "cf_id": c["cf_id"],
                        "kind": "locked_parameter_changed",
                        "parameter": param,
                        "previous": before,
                        "current": after,
                        "tolerance": tol,
                    }
                )
    return {
        "schema": "diff/1",
        "request_id": current["request_id"],
        "previous_iteration": previous["iteration"],
        "current_iteration": current["iteration"],
        "resolved": sorted(unmatched_prev),
        "persisting": sorted(persisting),
        "new": sorted(unmatched_cur),
        "critical_regressions": regressions,
        "ambiguities": ambiguities,
        "no_progress": bool(cur_ids) and prev_ids == cur_ids,
    }
