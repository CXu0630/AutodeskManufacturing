"""Triage: results (+ agent review) → generator issues, user items, advisories and the verdict.

Routing follows the Triage table in docs/validator.md, plus D-03 (group collapse), D-36 (conflicts) and D-37
(what counts as pending for the user).
"""

import copy

SEVERITY = ["minor", "major", "blocking"]
INPUT_PARAMS = {"tool_diameter", "cutter_diameter", "nearest_standard_tool_radius", "required_depth"}
PARAM_ALIASES = {
    "modeled_depth": "hole_depth",
    "cavity_depth": "pocket_depth",
    "feature_depth": "pocket_depth",
}

# Parameters that interact across rules (docs/coverage_plan.md); they drive related_rules in the brief.
INTERACTIONS = [
    ({"corner_radius"}, {"F-01", "F-02.1", "F-02.2", "F-03", "F-04", "F-05", "F-06", "F-07", "F-09", "P-07.3", "P-08", "A-08"}),
    ({"cavity_width", "gap"}, {"P-01.1", "P-01.2", "P-02", "P-07.3", "H-06.1", "H-06.2", "W-01.1", "W-01.2", "W-01.3", "W-02", "F-04"}),
    ({"pocket_depth", "cavity_depth", "feature_depth", "slot_depth", "region_depth"},
     {"P-01.1", "P-01.2", "P-02", "F-04", "F-07", "P-04", "P-07.2", "W-02"}),
    ({"hole_diameter"}, {"H-01", "H-02", "H-03.1", "H-03.2", "H-04", "H-06.1", "H-06.2", "T-01.1", "T-02.1", "T-03", "W-01.1", "W-01.2"}),
    ({"hole_depth", "modeled_depth"}, {"H-03.1", "H-03.2", "H-08", "H-09", "T-03", "H-11"}),
    ({"material_to_wall"}, {"H-05.1", "H-05.2", "H-06.1", "H-06.2", "H-07.1", "H-10.1", "H-10.2", "W-01.1", "W-01.2"}),
    ({"wall_thickness"}, {"W-01.1", "W-01.2", "W-01.3", "W-02", "H-06.1", "H-06.2", "P-07.3", "M-02"}),
    ({"wall_height"}, {"W-02", "P-01.1", "P-01.2"}),
    ({"floor_fillet_radius"}, {"F-08", "F-09", "F-10", "F-11"}),
    ({"thread_length", "thread_size", "thread_designation"}, {"T-01.1", "T-01.2", "T-02.1", "T-02.2", "T-03", "T-04", "T-05"}),
    ({"bounding_box", "overall_dimensions"}, {"S-01", "S-03", "TOL-02.1", "TOL-02.2", "TOL-03"}),
]  # fmt: skip


def check_params(check) -> list[str]:
    out = []
    for k in ("parameter", "numerator", "denominator", "left", "right"):
        v = check.get(k)
        if isinstance(v, str) and v.isidentifier() and v not in out:
            out.append(v)
    for sub in check.get("checks", []):
        out += [p for p in check_params(sub) if p not in out]
    return out


def base_severity(rule) -> str:
    if rule["ears"]["strength"] == "should":
        return "minor"
    return "blocking" if rule["rule_type"] in ("feasibility", "limit") else "major"


def fingerprint(rule_id, feature, cf_id, grid) -> str:
    if cf_id:
        return f"{rule_id}@{cf_id}"
    if not feature:
        return f"{rule_id}@part"
    snap = ",".join(f"{round(c / grid) * grid:g}" for c in feature["location"]["point_mm"])
    return f"{rule_id}@{feature['type']}@{snap}"


def _locator(feature):
    loc = feature["location"]
    return {"point_mm": loc["point_mm"], "direction": loc.get("axis"), "selector": None}


def apply_review(results, review):
    """Agent decisions and overrides (review.json) applied to a copy of the results."""
    results = copy.deepcopy(results)
    if not review:
        return results, [], []
    key = {(r["rule_id"], r["feature_id"]): r for r in results}
    questions = []
    for d in review["decisions"]:
        r = key.get((d["rule_id"], d["feature_id"]))
        if r is None or r["status"] != "review":
            continue
        if d["decision"] == "needs_user":
            questions.append((r, d["user_question"]))
        else:
            r.update(status=d["decision"], reason=f"agent review: {d['rationale']}")
    overrides = []
    for o in review["overrides"]:
        r = key.get((o["rule_id"], o["feature_id"]))
        if r is None or r["status"] != o["from"]:
            continue
        r.update(status=o["to"], reason=f"agent override: {o['reason']}")
        overrides.append(o)
    return results, questions, overrides


def triage(results_doc, inventory, ctx, rules, review=None) -> dict:
    by_id = {r["id"]: r for r in rules}
    feats = {f["feature_id"]: f for f in inventory["features"]}
    results, questions, overrides = apply_review(results_doc["results"], review)
    grid = ctx.options["fingerprint_grid_mm"]
    policy = ctx.options["assumption_policy"]

    # D-03: a failing shall absorbs same-group should statements on the same feature and parameters.
    fails = {
        (r["rule_group"], r["feature_id"]): r
        for r in results
        if r["status"] == "fail" and by_id[r["rule_id"]]["ears"]["strength"] == "shall"
    }
    preferred, collapsed = {}, set()
    for r in results:
        rule = by_id[r["rule_id"]]
        head = fails.get((r["rule_group"], r["feature_id"]))
        if rule["ears"]["strength"] != "should" or head is None:
            continue
        if check_params(rule["check"]) == check_params(by_id[head["rule_id"]]["check"]):
            preferred[id(head)] = rule["check"].get("value")
            if r["status"] == "fail":
                collapsed.add(id(r))

    issues, user_items, advisories = [], [], []

    def user(kind, summary, r=None, cf_id=None, detail=""):
        user_items.append(
            {
                "kind": kind,
                "rule_id": r["rule_id"] if r else None,
                "cf_id": cf_id,
                "feature_id": r["feature_id"] if r else None,
                "summary": summary,
                "detail": detail,
            }
        )

    seen_missing = {}
    for r in results:
        rule = by_id[r["rule_id"]]
        feature = feats.get(r["feature_id"])
        cf_id = (feature or {}).get("critical_feature_id")
        cf = ctx.critical_features.get(cf_id) if cf_id else None
        status = r["status"]
        if status == "advisory":
            advisories.append(
                {
                    "rule_id": r["rule_id"],
                    "feature_id": r["feature_id"],
                    "parameter": rule["check"]["parameter"],
                    "direction": rule["check"]["kind"],
                    "measured": r["measured"],
                    "preferred_value": rule["check"].get("target"),
                }
            )
        elif status == "review":
            q = next((q for rr, q in questions if rr is r), None)
            user("review", f"{r['rule_id']}: {r['reason'] or 'needs review'}", r, cf_id, q or "")
        elif status == "not_evaluated" and r["missing_inputs"]:
            key = (r["rule_id"], tuple(r["missing_inputs"]))
            if key in seen_missing:  # one item per rule and input, not per feature (D-40)
                seen_missing[key]["detail"] += f", {r['feature_id']}"
                continue
            msg = f"{r['rule_id']}: {r['reason']} (set {', '.join(r['missing_inputs'])})"
            user("missing_input", msg, r, cf_id, f"features: {r['feature_id']}" if r["feature_id"] else "")
            seen_missing[key] = user_items[-1]
        elif status == "fail" and id(r) not in collapsed:
            params = [PARAM_ALIASES.get(p, p) for p in check_params(rule["check"]) if p not in INPUT_PARAMS]
            locked = set((cf or {}).get("locked", []))
            if rule["provenance"]["assumption"] and policy == "review":
                user(
                    "assumption", f"{r['rule_id']} (assumption, no published source): {r['reason']}", r, cf_id
                )
            elif rule["ears"]["subject"] == "drawing" or rule["evaluation"] == "annotation":
                user("drawing", f"{r['rule_id']}: {r['reason']}", r, cf_id)
            elif cf and params and set(params) <= locked:
                user(
                    "conflict",
                    f"{cf_id} {cf['name']}: {r['rule_id']} fails ({r['reason']}), but "
                    f"{', '.join(params)} {'is' if len(params) == 1 else 'are'} locked.",
                    r,
                    cf_id,
                )
            else:
                issues.append(
                    _issue(
                        r,
                        rule,
                        feature,
                        cf,
                        params,
                        locked,
                        preferred.get(id(r)),
                        results,
                        by_id,
                        feats,
                        grid,
                    )
                )

    for b in inventory.get("bindings", []):
        if b["status"] != "bound":
            cf = ctx.critical_features.get(b["cf_id"], {})
            user(
                "binding",
                f"{b['cf_id']} {cf.get('name', '')}: binding {b['status']}; its rules were not evaluated",
                cf_id=b["cf_id"],
                detail=b.get("reason", ""),
            )
    for region in inventory.get("unrecognized", []):
        user(
            "unrecognized",
            f"unrecognized faces {region['faces']} near {region['point_mm']}: {region['reason']}",
        )
    rep = ctx.conversion_report
    if rep and (rep.get("hausdorff_mm", 0) > 1 or rep.get("dropped_step_errors")):
        user(
            "model_note",
            f"converted model deviates up to {rep.get('hausdorff_mm')} mm from the original; "
            "features (e.g. holes) may be missing, and missing features are not DFM findings (D-30)",
        )

    for i, item in enumerate(user_items, 1):
        item["item_id"] = f"U-{i}"
    issues.sort(key=lambda i: (SEVERITY.index(i["severity"]) * -1, i["issue_id"]))
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    if issues:
        verdict = "changes_required"
    elif user_items:
        verdict = "blocked_on_user"
    elif advisories:
        verdict = "pass_with_advisories"
    else:
        verdict = "pass"
    return {
        "results": results,
        "issues": issues,
        "user_items": user_items,
        "advisories": advisories,
        "overrides": overrides,
        "counts": counts,
        "verdict": verdict,
        "pending_user_count": len(user_items),
    }


def _issue(r, rule, feature, cf, params, locked, preferred_value, results, by_id, feats, grid):
    severity = base_severity(rule)
    if cf:  # one level higher on a bound critical feature
        severity = SEVERITY[min(SEVERITY.index(severity) + 1, 2)]
    check = rule["check"]
    neighbours = {r["feature_id"]} | set((feature or {}).get("adjacent_feature_ids", []))
    related_ids = set().union(*(ids for trig, ids in INTERACTIONS if trig & set(check_params(check))))
    related = [
        {
            "rule_id": o["rule_id"],
            "feature_id": o["feature_id"],
            "parameter": (
                check_params(by_id[o["rule_id"]]["check"]) or [by_id[o["rule_id"]]["check"]["kind"]]
            )[0],
            "current_margin": o["margin"],
            "status": o["status"],
        }
        for o in results
        if o is not r
        and o["rule_id"] in related_ids
        and o["feature_id"] in neighbours
        and o["status"] not in ("not_applicable", "not_evaluated")
    ]
    constraints = []
    if cf:
        constraints.append(f"keep {', '.join(sorted(locked))} of {cf['id']} {cf['name']} unchanged")
    for o in related:
        if o["status"] == "review":
            constraints.append(
                f"do not change {o['parameter']} on {o['feature_id']}: {o['rule_id']} is pending the user"
            )
    prov = rule["provenance"]
    return {
        "issue_id": fingerprint(rule["id"], feature, cf["id"] if cf else None, grid),
        "severity": severity,
        "rule": {
            "id": rule["id"],
            "group": rule["rule_group"],
            "ears_text": rule["ears"]["text"],
            "strength": rule["ears"]["strength"],
            "rule_type": rule["rule_type"],
            "rationale": rule["rationale"],
            "source_value": rule["source_value"],
            "provenance": {
                "tier": prov["tier"],
                "assumption": prov["assumption"],
                "override": rule.get("_override"),
            },
        },
        "feature": {
            "feature_id": r["feature_id"],
            "type": feature["type"] if feature else "part",
            "locator": _locator(feature) if feature else None,
            "measured_parameters": dict(feature["parameters"]) if feature else {},
            "model_parameters_hint": list((cf or {}).get("model_parameters", [])),
        },
        "check": {
            "kind": check["kind"],
            "parameter": " / ".join(check_params(check)) or check["kind"],
            "operator": check.get("operator"),
            "required": check.get("value"),
            "unit": r["unit"],
            "measured": r["measured"],
            "margin": r["margin"],
            "preferred_value": preferred_value,
        },
        "related_rules": sorted(related, key=lambda o: (o["rule_id"], o["feature_id"] or "")),
        "touches_critical_feature": cf["id"] if cf else None,
        "constraints_on_fix": constraints,
    }
