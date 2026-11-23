"""`cnc-dfm report`: features + results (+ review, + previous report) → report.json, report.md, brief.json.

The brief says what and why, never how: required values, rule data, related margins and constraints only.
"""

from .. import coverage, triage
from ..evaluate import applicable_rules
from .diff import diff as make_diff
from .markdown import render

ACCEPTANCE = [
    "no blocking or major issues",
    "no new issues",
    "locked parameters unchanged",
    "all critical features bind",
]


def _locked_values(cf, feature):
    out = {}
    for p in cf.get("locked", []):
        if p == "position":
            out[p] = feature["location"]["point_mm"]
        elif p in feature["parameters"]:
            out[p] = feature["parameters"][p]
    return out


def _coverage(results, rules):
    rows = {r["id"]: r for r in coverage.report()[0]}
    applicable = {r["id"] for r in rules}
    not_eval = sorted(
        {
            (r["rule_id"], r["reason"])
            for r in results
            if r["status"] == "not_evaluated" and not r["missing_inputs"]
        }
    )
    return {
        "evaluated": sum(r["status"] not in ("not_evaluated", "not_applicable") for r in results),
        "not_evaluated": [{"rule_id": i, "reason": reason or "not evaluated"} for i, reason in not_eval],
        "gaps": sorted(i for i in applicable if rows[i]["status"] == "gap"),
    }


def build(req, ctx, inventory, results_doc, review=None, previous=None):
    rules = applicable_rules(ctx)
    t = triage.triage(results_doc, inventory, ctx, rules, review)
    feats = {f["feature_id"]: f for f in inventory["features"]}
    bindings = {b["cf_id"]: b for b in inventory["bindings"]}
    cfs = []
    for cf_id, cf in sorted(ctx.critical_features.items()):
        b = bindings.get(cf_id, {"status": "not_found", "feature_id": None})
        feature = feats.get(b.get("feature_id"))
        cfs.append({
            "cf_id": cf_id, "name": cf["name"], "binding": b["status"], "feature_id": b.get("feature_id"),
            "issue_ids": [i["issue_id"] for i in t["issues"] if i["touches_critical_feature"] == cf_id],
            "user_item_ids": [u["item_id"] for u in t["user_items"] if u["cf_id"] == cf_id],
            "locked_values": _locked_values(cf, feature) if feature else {},
        })  # fmt: skip
    report = {
        "schema": "report/1",
        "request_id": req["request_id"],
        "iteration": req["iteration"],
        "model": {"path": req["model"]["path"], "parameters": req["model"].get("parameters") or {}},
        "context": {"material": ctx.material, "machine": ctx.machine},
        "verdict": t["verdict"],
        "pending_user_count": t["pending_user_count"],
        "regressions": False,
        "counts": t["counts"],
        "issues": t["issues"],
        "user_items": t["user_items"],
        "advisories": t["advisories"],
        "critical_features": cfs,
        "overrides": t["overrides"],
        "cross_checks": (review or {}).get("cross_checks", []),
        "coverage": _coverage(t["results"], rules),
        "diff": None,
    }
    if previous is not None:
        tolerances = {k: v.get("tolerances", []) for k, v in ctx.critical_features.items()}
        d = make_diff(previous, report, ctx.options["fingerprint_grid_mm"], tolerances)
        report["diff"] = d
        report["regressions"] = bool(d["new"] or d["critical_regressions"])
        if d["critical_regressions"]:
            report["verdict"] = "changes_required"  # a critical regression is always blocking
    return report, brief(report, ctx, inventory), render(report)


def brief(report, ctx, inventory):
    feats = {f["feature_id"]: f for f in inventory["features"]}
    locked = []
    for c in report["critical_features"]:
        cf = ctx.critical_features[c["cf_id"]]
        feature = feats.get(c["feature_id"])
        loc = cf["locator"]
        locked.append({
            "cf_id": c["cf_id"], "name": cf["name"], "function": cf["function"],
            "locator": {"point_mm": loc["point_mm"], "direction": loc.get("direction"), "selector": loc.get("selector")},
            "model_parameters": cf.get("model_parameters", []),
            "locked": c["locked_values"] if feature else {p: None for p in cf.get("locked", [])},
            "tolerances": cf.get("tolerances", []),
        })  # fmt: skip
    global_constraints = ["material and machine are fixed"]
    if ctx.machine.get("envelope_mm"):
        global_constraints.append(f"stay inside the machine envelope {ctx.machine['envelope_mm']} mm")
    regressions = (report["diff"] or {}).get("critical_regressions", [])
    for r in regressions:
        what = (
            "binding lost"
            if r["kind"] == "binding_lost"
            else f"{r['parameter']} changed {r['previous']} → {r['current']}"
        )
        global_constraints.append(f"restore {r['cf_id']}: {what} (locked)")
    issues = report["issues"]
    status = (
        "changes_required"
        if issues or regressions
        else ("blocked_on_user" if report["user_items"] else "clean")
    )
    return {
        "schema": "generator_brief/1",
        "request_id": report["request_id"],
        "iteration": report["iteration"],
        "model": report["model"],
        "status": status,
        "context": report["context"],
        "constraints": {"locked_features": locked, "global": global_constraints},
        "issues": issues,
        "advisories": report["advisories"],
        "pending_user": {
            "count": report["pending_user_count"],
            "summary": [
                f"{u['kind'].replace('_', ' ').capitalize()}: {u['summary']}" for u in report["user_items"]
            ],
        },
        "acceptance": ACCEPTANCE,
    }
