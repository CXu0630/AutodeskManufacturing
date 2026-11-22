"""Rule selection and evaluation: ruleset + features.json + context → results.json. Deterministic; no CadQuery."""

import math
from dataclasses import replace

from .. import plan, ruleset
from ..request import Context
from .core import Missing, Target, missing, result, thread_nominal_mm
from .kinds import EVALUATORS

THREAD_SELECTORS = {"tapped_hole", "blind_tapped_hole", "thread"}
PART_SELECTORS = {  # statements on these run once on the whole part
    "part", "untoleranced_size_or_location", "untoleranced_orientation_or_form", "untoleranced_angle",
    "toleranced_dimension", "sharp_outside_edge", "insert",
}  # fmt: skip
NOMINAL_THREAD_DIAMETER = {
    "T-01.1",
    "T-03",
}  # "hole diameter" = nominal thread size, not the tap drill (D-39)
CF_SELECTORS = {
    "thread_or_insert",
    "milled_feature_tolerance",
    "surface_finish_callout",
    "coated_toleranced_feature",
}
MATERIAL_DETAIL = {  # applies_to.material_detail → predicate on (class, tags) (D-10)
    "mild steel": lambda cls, tags: "mild_steel" in tags,
    "aluminum or plastic": lambda cls, tags: cls == "plastic" or "aluminum" in tags,
}


def _cf_targets(selector, part, inventory, ctx: Context, bound):
    out = []
    for cf_id, cf in sorted(ctx.critical_features.items()):
        if cf_id not in bound or selector not in _cf_rule_selectors(cf, ctx):
            continue
        if selector == "milled_feature_tolerance":
            out += [Target(part, bound[cf_id], cf, tol, inventory) for tol in cf["tolerances"]]
        else:
            out.append(Target(part, bound[cf_id], cf, inventory=inventory))
    return out


def _targets(rule, inventory, ctx, bound):
    """Targets, or a single (status, reason) when there is nothing to evaluate on."""
    part, sel = inventory["part"], rule["feature"]
    kind = rule["check"]["kind"]
    if sel in PART_SELECTORS or kind in ("absence", "presence", "manual"):
        return [Target(part, inventory=inventory)]
    if sel in CF_SELECTORS:
        return _cf_targets(sel, part, inventory, ctx, bound) or (
            "not_applicable",
            f"no critical feature declares {sel}",
        )
    if sel not in inventory.get("recognized_selectors", []):
        return ("not_evaluated", f"no recognizer for {sel}")
    feats = [f for f in inventory["features"] if sel in f["selectors"]]
    if not feats:
        return ("not_applicable", f"no {sel} in the part")
    return [
        Target(part, f, ctx.critical_features.get(f.get("critical_feature_id")), inventory=inventory)
        for f in feats
    ]


def _gate(rule, target: Target, ctx: Context):
    """None if the statement's 'Where …' condition holds; else ('not_applicable', reason) or Missing."""
    detail = rule["applies_to"].get("material_detail")
    if detail:
        tags = ctx.material.get("tags")
        if tags is None:
            return Missing(f"material tags needed for '{detail}'", "context.material.tags")
        if not MATERIAL_DETAIL[detail](ctx.material["class"], tags):
            return ("not_applicable", f"material is not {detail}")
    rid, cf, feat = rule["id"], target.cf or {}, target.feature or {}
    if rid == "H-08" and feat.get("parameters", {}).get("hole_type") == "blind":
        allowed = ctx.inputs.get("through_hole_allowed")
        if allowed is None:
            return Missing("can this blind hole be through?", "context.inputs.through_hole_allowed")
        tol = ctx.options["binding_tolerance_mm"]
        if not any(math.dist(loc["point_mm"], feat["location"]["point_mm"]) <= tol for loc in allowed):
            return ("not_applicable", "hole must stay blind")
    if rid == "H-12" and not cf.get("seat_required"):
        return ("not_applicable", "no seat required")
    if rid == "P-03" and not (cf.get("mating") or {}).get("square_corners"):
        return ("not_applicable", "no square-cornered mating part declared")
    if rid == "T-06":
        wear = (cf.get("thread") or {}).get("wear_concern")
        if wear is None:
            return Missing("is the thread subject to wear?", "critical_features[].thread.wear_concern")
        if not wear:
            return ("not_applicable", "thread not subject to wear")
    if rid == "A-09":
        if ctx.blank_type is None:
            return Missing("blank type not given", "context.blank.type")
        if ctx.blank_type == "stock":
            return ("not_applicable", "machined from stock")
    if rid == "A-10" and ctx.production_volume is None:
        return Missing("production volume not given", "context.production_volume")
    if rid == "M-01.2" and ctx.material.get("hardness_hrc") is None:
        tags = ctx.material.get("tags")
        if tags is not None and "hardened" not in tags:
            return ("not_applicable", "material is not hardened")
    return None


def _declared_functional(rule, target, ctx):
    """TOL-06 and similar: a failing value the user declared functional (context.inputs.functional_features)."""
    param = rule["check"].get("parameter")
    point = (target.feature or {}).get("location", {}).get("point_mm") or (
        (target.cf or {}).get("locator") or {}
    ).get("point_mm")
    tol = ctx.options["binding_tolerance_mm"]
    for d in ctx.inputs.get("functional_features", []):
        if d["item"] == param and (
            d["locator"] is None or (point and math.dist(d["locator"]["point_mm"], point) <= tol)
        ):
            return d["reason"]
    return None


def evaluate_rule(rule, target: Target, ctx: Context, env) -> dict:
    if rule["id"] in plan.BY_DESIGN:
        return result(rule, target, "not_evaluated", reason=f"by design: {plan.BY_DESIGN[rule['id']]}")
    thread = (target.cf or {}).get("thread")
    if (
        rule["id"] in NOMINAL_THREAD_DIAMETER
        and thread
        and target.feature
        and thread_nominal_mm(thread["spec"])
    ):
        params = {**target.feature["parameters"], "hole_diameter": thread_nominal_mm(thread["spec"])}
        target = replace(target, feature={**target.feature, "parameters": params})
    gate = _gate(rule, target, ctx)
    if isinstance(gate, Missing):
        return missing(rule, target, gate)
    if gate:
        return result(rule, target, gate[0], reason=gate[1])
    out = EVALUATORS[rule["check"]["kind"]](rule, rule["check"], target, ctx, env)
    if (
        out["status"] == "fail"
        and "functional_requirement" in rule["inputs_required"]
        and rule["check"]["kind"] not in ("absence", "presence")
    ):
        reason = _declared_functional(rule, target, ctx)
        if reason:
            out.update(status="pass", reason=f"declared functional: {reason}")
    if out["status"] in ("pass", "fail") and target.confidence == "low":
        out.update(
            status="review",
            reason=f"low-confidence geometry; script says {out['status']}. {out['reason']}".strip(),
        )
    unknown = out["status"] == "not_evaluated" and not out["missing_inputs"]
    if (out["status"] in ("pass", "fail", "review") or unknown) and rule["id"] in plan.REVIEW_ONLY:
        said = f"script says {out['status']}. " if out["status"] in ("pass", "fail") else ""
        out.update(
            status="review",
            reason=f"review-only ({plan.REVIEW_ONLY[rule['id']]}); {said}{out['reason']}".strip(),
        )
    return out


def _cf_rule_selectors(cf, ctx):
    sel = {cf["type"]}
    if cf.get("thread"):
        sel |= THREAD_SELECTORS | {"thread_or_insert"}
    if cf.get("tolerances"):
        sel.add("milled_feature_tolerance")
    if cf.get("surface_finish_ra_um") is not None:
        sel.add("surface_finish_callout")
    if ctx.finish and (cf.get("tolerances") or cf.get("thread")):
        sel.add("coated_toleranced_feature")
    return sel


def evaluate_all(rules: list[dict], inventory: dict, ctx: Context) -> list[dict]:
    env = {"rules": rules}
    bindings = {b["cf_id"]: b for b in inventory.get("bindings", [])}
    feats = {f["feature_id"]: f for f in inventory["features"]}
    bound = {cf_id: feats[b["feature_id"]] for cf_id, b in bindings.items() if b["status"] == "bound"}
    out = []
    for rule in rules:
        targets = _targets(rule, inventory, ctx, bound)
        if rule["id"] in plan.BY_DESIGN:
            targets = ("not_evaluated", f"by design: {plan.BY_DESIGN[rule['id']]}")
        if isinstance(targets, tuple):
            status, reason = targets
            if status == "not_evaluated" and rule["id"] in plan.REVIEW_ONLY:
                status, reason = "review", f"{reason}; review-only ({plan.REVIEW_ONLY[rule['id']]})"
            out.append(result(rule, None, status, reason=reason))
        else:
            out += [evaluate_rule(rule, t, ctx, env) for t in targets]
        for cf_id, cf in sorted(
            ctx.critical_features.items()
        ):  # failed bindings: rules on that CF are not evaluated
            if cf_id not in bound and rule["feature"] in _cf_rule_selectors(cf, ctx):
                status = bindings.get(cf_id, {}).get("status", "not_found")
                out.append(
                    result(rule, None, "not_evaluated", reason=f"{cf_id} {cf['name']}: binding {status}")
                )
    order = {r["id"]: i for i, r in enumerate(rules)}
    return sorted(out, key=lambda r: (order[r["rule_id"]], r["feature_id"] or "", r["reason"]))


def evaluate_request(req: dict, ctx: Context, inventory: dict) -> dict:
    rules = applicable_rules(ctx)
    meta = ruleset.load()["ruleset"]
    return {
        "schema": "rule_results/1",
        "request_id": req["request_id"],
        "iteration": req["iteration"],
        "ruleset": {"id": meta["id"], "version": meta["version"], "overrides": list(ctx.overrides)},
        "results": evaluate_all(rules, inventory, ctx),
    }


def applicable_rules(ctx: Context) -> list[dict]:
    rules = ruleset.applicable(ruleset.load()["rules"], ctx.material["class"], ctx.machine["config"])
    return ruleset.apply_overrides(rules, ctx.overrides)
