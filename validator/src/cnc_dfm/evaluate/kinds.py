"""One evaluator per ruleset check.kind (D-38). Each returns a RuleResult dict; unknown is never pass."""

import math

from .core import (
    OPS,
    Missing,
    Value,
    band,
    compare,
    get,
    missing,
    resolution,
    result,
    thread_nominal_mm,
)

EVALUATORS = {}


def evaluator(kind):
    def register(fn):
        EVALUATORS[kind] = fn
        return fn

    return register


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


@evaluator("threshold")
def threshold(rule, check, target, ctx, env):
    v = get(check["parameter"], target, ctx)
    if isinstance(v, Missing):
        return missing(rule, target, v, unit=check["unit"])
    if not _num(v.value):
        return result(
            rule,
            target,
            "review",
            measured=v.value,
            unit=check["unit"],
            reason=f"{check['parameter']} is not a number",
        )
    unc = v.uncertainty + resolution(check["unit"])
    status, margin = compare(v.value, check["operator"], check["value"], band(rule, check["value"], unc, ctx))
    return result(
        rule,
        target,
        status,
        measured=v.value,
        required=f"{check['operator']} {check['value']}",
        unit=check["unit"],
        margin=margin,
        uncertainty=unc,
        reason=_reason(status, check["parameter"], v.value, check["operator"], check["value"], unc),
    )


def _reason(status, name, measured, op, limit, unc):
    if status == "pass":
        return ""
    if status == "review":
        return f"inside the margin band: |{measured} - {limit}| <= {round(unc, 3)}"
    if op == "==":
        return f"{name} {measured} is not {limit} within {round(unc, 3)}"
    return f"{name} {measured} is not {op} {limit}"


@evaluator("ratio")
def ratio(rule, check, target, ctx, env):
    n, d = get(check["numerator"], target, ctx), get(check["denominator"], target, ctx)
    for v in (n, d):
        if isinstance(v, Missing):
            return missing(rule, target, v)
    label = f"{check['numerator']} / {check['denominator']}"
    op, limit = check["operator"], check["value"]
    if d.value == 0:
        if op in ("<", "<="):
            return result(
                rule,
                target,
                "fail",
                measured=None,
                required=f"{op} {limit}",
                reason=f"{check['denominator']} is 0, so {label} is unbounded",
            )
        return result(rule, target, "review", reason=f"{check['denominator']} is 0")
    r = n.value / d.value
    if d.bound == "upper":  # denominator is at most d.value, so r is a lower bound on the true ratio (D-12)
        if op in ("<", "<=") and not OPS[op](r, limit):
            return result(
                rule,
                target,
                "fail",
                measured=round(r, 3),
                required=f"{op} {limit}",
                margin=limit - r,
                reason=f"{label} is at least {round(r, 3)} even with the largest tool that fits",
            )
        return missing(
            rule,
            target,
            Missing(
                "tool diameter unknown; bound is inconclusive", f"context.inputs.{check['denominator']}_mm"
            ),
        )
    unc = abs(r) * (n.uncertainty / abs(n.value) if n.value else 0) + abs(r) * d.uncertainty / abs(d.value)
    status, margin = compare(r, op, limit, band(rule, limit, unc, ctx))
    return result(
        rule,
        target,
        status,
        measured=round(r, 3),
        required=f"{op} {limit}",
        margin=margin,
        uncertainty=unc,
        reason=_reason(status, label, round(r, 3), op, limit, unc),
    )


def _rule_reference(text, env):
    """W-01.3's right side "W-01 minimum for material" → the applicable W-01 shall threshold (D-08)."""
    group = text.split()[0]
    for r in env["rules"]:
        if (
            r["rule_group"] == group
            and r["ears"]["strength"] == "shall"
            and r["check"]["kind"] == "threshold"
        ):
            return Value(r["check"]["value"]), r["check"].get("unit")
    return Missing(f"no applicable {group} minimum"), None


@evaluator("comparison")
def comparison(rule, check, target, ctx, env):
    left = get(check["left"], target, ctx)
    right, unit = (
        (get(check["right"], target, ctx), None)
        if check["right"].isidentifier()
        else _rule_reference(check["right"], env)
    )
    for v in (left, right):
        if isinstance(v, Missing):
            return missing(rule, target, v)
    unc = left.uncertainty + right.uncertainty
    op = check["operator"]
    status, margin = compare(left.value, op, right.value, unc)
    return result(
        rule,
        target,
        status,
        measured=left.value,
        required=f"{op} {right.value}",
        unit=unit or "mm",
        margin=margin,
        uncertainty=unc,
        reason=_reason(status, check["left"], left.value, op, right.value, unc),
    )


def _advisory(direction):
    def run(rule, check, target, ctx, env):
        v = get(check["parameter"], target, ctx)
        if isinstance(v, Missing):
            return missing(rule, target, v)
        return result(
            rule,
            target,
            "advisory",
            measured=v.value,
            required=direction,
            reason=f"{direction} {check['parameter']}"
            + (f" (target {check['target']})" if "target" in check else ""),
        )

    return run


EVALUATORS["maximize"] = _advisory("maximize")
EVALUATORS["minimize"] = _advisory("minimize")

# Absence / presence items that are also recognizer selectors: presence = any feature with that selector.
ITEM_SELECTORS = {
    "floor_fillet": "floor_fillet",
    "partial_hole": "partial_hole",
    "undercut": "undercut",
    "hole_cavity_intersection": "hole_intersecting_cavity",
}


def item_presence(item, inventory):
    """(present, feature_ids) or (None, []) when unknown (D-34)."""
    known = inventory["part"].get("items", {}).get(item)
    selector = ITEM_SELECTORS.get(item)
    ids = sorted(f["feature_id"] for f in inventory["features"] if selector and selector in f["selectors"])
    if known is not None:
        return known, ids
    if selector and selector in inventory.get("recognized_selectors", []):
        return bool(ids), ids
    return None, []


def _declared_functional(item, inventory, ids, ctx):
    """True if every offending feature is declared functional; None if no declaration list was given."""
    decls = ctx.inputs.get("functional_features")
    if decls is None:
        return None
    decls = [d for d in decls if d["item"] == item]
    if not ids:
        return bool(decls)
    feats = {f["feature_id"]: f for f in inventory["features"]}
    tol = ctx.options["binding_tolerance_mm"]
    return all(
        any(
            d["locator"] is None
            or math.dist(d["locator"]["point_mm"], feats[i]["location"]["point_mm"]) <= tol
            for d in decls
        )
        for i in ids
    )


def _presence(want_present):
    def run(rule, check, target, ctx, env):
        item, inv = check["item"], target.inventory
        present, ids = item_presence(item, inv)
        if present is None:
            return missing(rule, target, Missing(f"presence of {item} is unknown (no recognizer)"))
        measured = present
        if present == want_present:
            return result(
                rule, target, "pass", measured=measured, required="present" if want_present else "absent"
            )
        if not want_present and "functional_requirement" in rule["inputs_required"]:
            declared = _declared_functional(item, inv, ids, ctx)
            if declared:
                return result(
                    rule,
                    target,
                    "pass",
                    measured=measured,
                    required="absent unless functional",
                    reason="declared functional in context.inputs.functional_features",
                )
            if declared is None:
                return result(
                    rule,
                    target,
                    "review",
                    measured=measured,
                    required="absent unless functional",
                    reason=f"{item} present; is it required for form or function?",
                    missing_inputs=["context.inputs.functional_features"],
                )
        return result(
            rule,
            target,
            "fail",
            measured=measured,
            required="present" if want_present else "absent",
            reason=f"{item} {'missing' if want_present else 'present'}"
            + (f": {', '.join(ids)}" if ids else ""),
        )

    return run


EVALUATORS["absence"] = _presence(False)
EVALUATORS["presence"] = _presence(True)


def _catalog(rule, check, ctx):
    """(values, missing-input path). Values are numbers or designations."""
    tools = ctx.tools or {}
    name = check["catalog"]
    if name == "bullnose_corner_radii":
        return tools.get("bullnose_corner_radii_mm"), "shop_profile.tools.bullnose_corner_radii_mm"
    if name == "standard_drill_sizes":
        return tools.get("drills_mm"), "shop_profile.tools.drills_mm"
    if name == "thread_series":
        return ctx.thread_series, "shop_profile.thread_series"
    if name == "standard_stock_sizes":
        return ctx.stock_sizes_mm, "shop_profile.stock_sizes_mm"
    if name == "keyseat_and_form_cutters":
        cutters = tools.get("keyseat_cutters")
        vals = (
            sorted({c[k] for c in cutters for k in ("width_mm",)} | {c["diameter_mm"] / 2 for c in cutters})
            if cutters
            else None
        )
        return vals, "shop_profile.tools.keyseat_cutters"
    if name == "standard_cutters":
        mills = tools.get("end_mills")
        vals = (
            sorted(
                {m["diameter_mm"] for m in mills}
                | {m["diameter_mm"] / 2 for m in mills}
                | {m.get("corner_radius_mm") for m in mills if m.get("corner_radius_mm")}
            )
            if mills
            else None
        )
        return vals, "shop_profile.tools.end_mills"
    raise KeyError(f"{rule['id']}: unknown catalog {name}")


def _norm(s):
    return " ".join(str(s).upper().split())


@evaluator("standard_size")
def standard_size(rule, check, target, ctx, env):
    v = get(check["parameter"], target, ctx)
    if isinstance(v, Missing):
        return missing(rule, target, v)
    catalog, path = _catalog(rule, check, ctx)
    if not catalog:
        return missing(rule, target, Missing(f"no {check['catalog']} catalog in the shop profile", path))
    tol = max(v.uncertainty, 0.001)
    measured = v.value
    if isinstance(measured, str):
        ok = _norm(measured) in {_norm(c) for c in catalog}
        reasons = [] if ok else [f"{measured} is not in {check['catalog']}"]
        if "minimum" in check:
            nominal = thread_nominal_mm(measured)
            mins = [thread_nominal_mm(m) for m in check["minimum"].values()]
            if nominal is None:
                return result(
                    rule, target, "review", measured=measured, reason=f"cannot read thread size {measured!r}"
                )
            if nominal < min(mins):
                ok = False
                reasons.append(f"{measured} is smaller than {' / '.join(check['minimum'].values())}")
        return result(
            rule,
            target,
            "pass" if ok else "fail",
            measured=measured,
            required=f"in {check['catalog']}",
            reason="; ".join(reasons),
        )
    if check["parameter"] == "overall_dimensions":  # vector: sorted dims equal a stock size (S-03)
        dims = sorted(measured, reverse=True)
        dists = [max(abs(a - b) for a, b in zip(dims, sorted(s, reverse=True))) for s in catalog]
        best = min(dists)
        status = "pass" if best <= tol else "fail"
        return result(
            rule,
            target,
            status,
            measured=measured,
            required=f"in {check['catalog']}",
            unit="mm",
            margin=-best,
            uncertainty=tol,
            reason="" if status == "pass" else f"nearest stock differs by {round(best, 3)} mm",
        )
    values = measured if isinstance(measured, list) else [measured]
    worst = max(min(abs(x - c) for c in catalog) for x in values)
    status = "pass" if worst <= tol else "fail"
    return result(
        rule,
        target,
        status,
        measured=measured,
        required=f"in {check['catalog']}",
        unit="mm",
        margin=-worst,
        uncertainty=tol,
        reason=""
        if status == "pass"
        else f"{check['parameter']} {measured} is {round(worst, 3)} mm from the nearest {check['catalog']} size",
    )


@evaluator("enum_value")
def enum_value(rule, check, target, ctx, env):
    v = get(check["parameter"], target, ctx)
    if isinstance(v, Missing):
        return missing(rule, target, v)
    ok = v.value == check["value"]
    return result(
        rule,
        target,
        "pass" if ok else "fail",
        measured=v.value,
        required=check["value"],
        reason="" if ok else f"{check['parameter']} is {v.value!r}, not {check['value']!r}",
    )


def _unit(d):
    n = math.sqrt(sum(x * x for x in d))
    return [x / n for x in d]


PRINCIPAL = {
    "+X": [1, 0, 0],
    "-X": [-1, 0, 0],
    "+Y": [0, 1, 0],
    "-Y": [0, -1, 0],
    "+Z": [0, 0, 1],
    "-Z": [0, 0, -1],
}


def as_vector(d):
    return PRINCIPAL[d] if isinstance(d, str) else _unit(d)


def angle_deg(a, b):
    a, b = as_vector(a), as_vector(b)
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))))


@evaluator("accessibility")
def accessibility(rule, check, target, ctx, env):
    """Count the feature's access directions the machine can use (D-11, D-26)."""
    dirs = target.feature.get("access_directions") if target.feature else None
    if dirs is None:
        return missing(rule, target, Missing("access directions not computed"))
    model = check.get("access_model") or (
        "spindle_axis_per_setup" if ctx.machine["config"] == "3-axis" else "machine_tool_orientation_space"
    )
    if model == "spindle_axis_per_setup":
        setups = ctx.machine.get("setups") or list(PRINCIPAL)
        usable = [d for d in dirs if any(angle_deg(d, s) < 0.01 for s in setups)]
    else:
        kin = ctx.machine.get("kinematics")
        if not kin:
            return missing(
                rule, target, Missing("machine kinematics not given", "context.machine.kinematics")
            )
        reach = max(abs(t) for t in kin["tilt_deg"])
        usable = [d for d in dirs if angle_deg(d, "+Z") <= reach + 0.01]
    n = len(usable)
    status = "pass" if n >= check["min_access_directions"] else "fail"
    return result(
        rule,
        target,
        status,
        measured=n,
        required=f">= {check['min_access_directions']}",
        margin=n - check["min_access_directions"],
        reason=""
        if status == "pass"
        else f"no usable tool access direction ({model}; feature directions {dirs})",
    )


@evaluator("collision")
def collision(rule, check, target, ctx, env):
    return result(
        rule,
        target,
        "not_evaluated",
        reason="tool, holder and fixture collision is not modelled (A-12, by design)",
    )


@evaluator("envelope")
def envelope(rule, check, target, ctx, env):
    v = get(check["parameter"], target, ctx)
    if isinstance(v, Missing):
        return missing(rule, target, v)
    dims, lim = sorted(v.value, reverse=True), sorted(check["value"], reverse=True)
    margin = min(b - a for a, b in zip(dims, lim))
    status, _ = compare(margin, ">=", 0, band(rule, 0, v.uncertainty, ctx))
    return result(
        rule,
        target,
        status,
        measured=v.value,
        required=f"<= {check['value']}",
        unit="mm",
        margin=margin,
        uncertainty=v.uncertainty,
        reason="" if status == "pass" else f"part {v.value} vs envelope {check['value']}",
    )


ANNOTATION_FIELDS = {  # annotation item -> (getter on the critical feature, only-when)
    "thread_type": (lambda cf: (cf.get("thread") or {}).get("type"), None),
    "hole_size": (lambda cf: (cf.get("thread") or {}).get("spec"), None),
    "thread_depth": (lambda cf: (cf.get("thread") or {}).get("depth_mm"), None),
    "countersinks": (lambda cf: (cf.get("thread") or {}).get("countersink"), None),
    "insert_part_number": (
        lambda cf: ((cf.get("thread") or {}).get("insert") or {}).get("part_number"),
        "insert",
    ),
    "insert_orientation": (
        lambda cf: ((cf.get("thread") or {}).get("insert") or {}).get("orientation"),
        "insert",
    ),
    "insert_depth": (lambda cf: ((cf.get("thread") or {}).get("insert") or {}).get("depth_mm"), "insert"),
    "insert_install_face": (
        lambda cf: ((cf.get("thread") or {}).get("insert") or {}).get("install_face"),
        "insert",
    ),
    "tolerance_before_or_after_finish": (lambda cf: cf.get("finish_tolerance_applies"), None),
    "masking": (lambda cf: cf.get("masking"), None),
}


@evaluator("annotation")
def annotation(rule, check, target, ctx, env):
    cf = target.cf
    absent = []
    for item in check["required"]:
        if item not in ANNOTATION_FIELDS:
            return result(rule, target, "review", reason=f"no data field for callout {item}")
        getter, only = ANNOTATION_FIELDS[item]
        if only == "insert" and (cf.get("thread") or {}).get("type") != "insert":
            continue
        if getter(cf) is None:
            absent.append(item)
    status = "fail" if absent else "pass"
    return result(
        rule,
        target,
        status,
        measured=absent,
        required=check["required"],
        reason=f"{cf['id']} has no {', '.join(absent)}" if absent else "",
    )


@evaluator("default_tolerance")
def default_tolerance(rule, check, target, ctx, env):
    stated = ctx.general_tolerance_mm
    req = check["plus_minus"]
    if stated is None:
        return result(
            rule,
            target,
            "pass",
            required=f"±{req}",
            unit="mm",
            reason=f"no general tolerance stated; the ±{req} mm default applies",
        )
    status = "pass" if stated >= req else "fail"
    return result(
        rule,
        target,
        status,
        measured=stated,
        required=f">= ±{req}",
        unit="mm",
        margin=stated - req,
        reason=""
        if status == "pass"
        else f"general tolerance ±{stated} mm is tighter than the ±{req} mm default",
    )


def _table_row(rows, key, length, operation=None):
    for row in rows:
        if operation is not None and row.get("operation") != operation:
            continue
        cap = row[key]
        if cap is None or length <= cap:
            return row
    return None


@evaluator("tolerance_table")
def tolerance_table(rule, check, target, ctx, env):
    unit = check["unit"]
    if (
        check["lookup_key"] == "operation_and_basic_dimension_max_mm"
    ):  # TOL-05, per critical-feature tolerance
        tol = target.tolerance
        if "fit" in tol:
            return result(
                rule,
                target,
                "not_evaluated",
                reason=f"{target.cf['id']}: ISO fit {tol['fit']} is not converted to ± limits",
            )
        if not tol.get("operation"):
            return missing(
                rule,
                target,
                Missing(
                    f"{target.cf['id']}: milling operation not given",
                    "critical_features[].tolerances[].operation",
                ),
            )
        row = _table_row(check["rows"], "basic_dimension_max_mm", tol["nominal"], tol["operation"])
        if row is None:
            return result(
                rule,
                target,
                "not_evaluated",
                reason=f"{tol['operation']} {tol['nominal']} mm is outside the table",
            )
        stated = (tol["upper"] - tol["lower"]) / 2
    else:  # TOL-02 / TOL-03: length-based default for the whole part
        length = max(target.part["bbox_mm"]["size"])
        row = _table_row(check["rows"], "part_length_max_mm", length)
        stated = ctx.general_angle_tolerance_deg if unit == "deg" else ctx.general_form_tolerance_mm
        if stated is None:
            return result(
                rule,
                target,
                "pass",
                required=f"±{row['plus_minus']}",
                unit=unit,
                reason=f"none stated; the ±{row['plus_minus']} {unit} default for a {round(length, 1)} mm part applies",
            )
    req = row["plus_minus"]
    status = "pass" if stated >= req else "fail"
    return result(
        rule,
        target,
        status,
        measured=round(stated, 4),
        required=f">= ±{req}",
        unit=unit,
        margin=stated - req,
        reason="" if status == "pass" else f"±{round(stated, 4)} {unit} is tighter than ±{req} {unit}",
    )


@evaluator("compound")
def compound(rule, check, target, ctx, env):
    parts = [EVALUATORS[c["kind"]](rule, c, target, ctx, env) for c in check["checks"]]
    for status in ("fail", "not_evaluated", "review"):
        hit = [p for p in parts if p["status"] == status]
        if hit:
            out = dict(hit[0])
            out["reason"] = "; ".join(p["reason"] for p in hit if p["reason"])
            out["missing_inputs"] = sorted({m for p in parts for m in p["missing_inputs"]})
            return out
    return result(
        rule, target, "pass", measured=[p["measured"] for p in parts], required=[p["required"] for p in parts]
    )


@evaluator("manual")
def manual(rule, check, target, ctx, env):
    return result(rule, target, "review", reason=check["description"])
