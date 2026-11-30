"""Shared evaluation pieces: targets, parameter lookup, comparison with the margin band, result records."""

import math
import operator
import re
from dataclasses import dataclass

from ..request import Context

OPS = {
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
    ">=": operator.ge,
    ">": operator.gt,
}
ANGLE_RESOLUTION_DEG = 0.01  # angles are rounded to 0.01 deg (docs/validator.md, Invariants)
LENGTH_RESOLUTION_MM = 0.001


@dataclass
class Target:
    """What one rule is evaluated on: a recognized feature, a critical feature's data, or the whole part."""

    part: dict  # features.json "part"
    feature: dict | None = None
    cf: dict | None = None
    tolerance: dict | None = None  # one critical-feature tolerance (TOL-05)
    inventory: dict | None = None

    @property
    def feature_id(self):
        return self.feature["feature_id"] if self.feature else None

    @property
    def uncertainty(self) -> float:
        src = self.feature if self.feature else self.part
        return float(src.get("uncertainty_mm", LENGTH_RESOLUTION_MM))

    @property
    def confidence(self):
        return self.feature["confidence"] if self.feature else None


@dataclass
class Value:
    value: object
    uncertainty: float = 0.0
    bound: str | None = None  # "upper": the true value is at most `value` (D-12 tool bound)


@dataclass
class Missing:
    reason: str
    missing_input: str | None = None  # request / shop-profile path, when the gap is an input


def result(
    rule,
    target: Target | None,
    status,
    *,
    measured=None,
    required=None,
    unit=None,
    margin=None,
    uncertainty=None,
    reason="",
    missing_inputs=(),
    confidence=None,
) -> dict:
    out = {
        "rule_id": rule["id"],
        "rule_group": rule["rule_group"],
        "feature_id": target.feature_id if target else None,
        "status": status,
        "measured": measured,
        "required": required,
        "unit": unit,
        "margin": margin,
        "uncertainty": uncertainty,
        "reason": reason,
        "missing_inputs": sorted(set(missing_inputs)),
        "confidence": confidence if confidence is not None else (target.confidence if target else None),
    }
    if rule.get("_override"):
        out["override_applied"] = rule["_override"]["file"]
    return out


def missing(rule, target, m: Missing, **kw) -> dict:
    return result(
        rule,
        target,
        "not_evaluated",
        reason=m.reason,
        missing_inputs=[m.missing_input] if m.missing_input else [],
        **kw,
    )


def band(rule, limit, uncertainty: float, ctx: Context) -> float:
    """Margin band: measurement uncertainty plus the approx tolerance where check.approx (D-18)."""
    approx = (
        ctx.approx_rel * abs(limit)
        if rule["check"].get("approx") and isinstance(limit, (int, float))
        else 0.0
    )
    return uncertainty + approx


def compare(measured: float, op: str, limit: float, band_width: float) -> tuple[str, float]:
    """Status and signed margin (negative = violation). `==` passes within the band (D-07); for other
    operators a value inside a non-zero band is review (D-18)."""
    gap = measured - limit
    margin = {"<": -gap, "<=": -gap, ">": gap, ">=": gap, "==": -abs(gap), "!=": abs(gap)}[op]
    if op == "==":
        return ("pass" if abs(gap) <= band_width else "fail"), margin
    if band_width > 0 and abs(gap) <= band_width:
        return "review", margin
    return ("pass" if OPS[op](measured, limit) else "fail"), margin


def resolution(unit) -> float:
    return ANGLE_RESOLUTION_DEG if unit == "deg" else 0.0


# ---- parameter lookup -------------------------------------------------------------------------------


def _locator_matches(locator, point, tol) -> bool:
    if locator is None:
        return True
    return math.dist(locator["point_mm"], point) <= tol


def _tool_for(target: Target, ctx: Context):
    """Tool diameter for F-07 / P-04 (D-12): input, else the largest shop end mill that fits the corners."""
    feat = target.feature
    point = feat["location"]["point_mm"]
    for item in ctx.inputs.get("tool_diameter_mm", []):
        if _locator_matches(item["locator"], point, ctx.options["binding_tolerance_mm"]):
            return Value(float(item["value"]))
    radius = feat["parameters"].get("min_concave_radius_or_gap")
    if radius is None:
        radius = feat["parameters"].get("corner_radius")
    if radius is None:
        return Missing(
            "no tool diameter input and no concave radius on the feature", "context.inputs.tool_diameter_mm"
        )
    if ctx.tools and ctx.tools.get("end_mills"):
        fits = [
            m["diameter_mm"]
            for m in ctx.tools["end_mills"]
            if m["diameter_mm"] / 2 <= radius + LENGTH_RESOLUTION_MM
        ]
        if not fits:
            return Missing(f"no shop end mill fits the {radius} mm concave radius (see F-02 / F-03)")
        return Value(max(fits))
    return Value(2 * radius, bound="upper")  # no shop tools: only an upper bound (D-12)


F03_CLEARANCE = 1.3  # F-03: corner radius / tool radius


def _nearest_tool_radius(target: Target, ctx: Context):
    """F-03's "closest standard tool" is the one the shop would plan for the corner (D-60), as
    shops/presets/auto_select.py plans it: the largest end mill that reaches the pocket depth and leaves
    1.3 × clearance; else the largest that fits the radius at all (tight, so F-03 fails); else the smallest."""
    feat = target.feature["parameters"]
    radius, depth = feat.get("corner_radius"), feat.get("pocket_depth")
    mills = (ctx.tools or {}).get("end_mills")
    if not mills:
        return Missing("no shop end mills", "shop_profile.tools.end_mills")
    if radius is None:
        return Missing("corner_radius not measured")
    reach = [m for m in mills if depth is None or m.get("reach_mm") is None
             or m["reach_mm"] >= depth - LENGTH_RESOLUTION_MM] or mills   # reach itself is F-04's question
    radii = sorted(m["diameter_mm"] / 2 for m in reach)
    clear = [r for r in radii if r * F03_CLEARANCE <= radius + LENGTH_RESOLUTION_MM]
    fits = [r for r in radii if r <= radius + LENGTH_RESOLUTION_MM]
    return Value(clear[-1] if clear else fits[-1] if fits else radii[0])


def _cf_thread(target: Target):
    return (target.cf or {}).get("thread")


def get(name: str, target: Target, ctx: Context):
    """Value of a ruleset parameter for this target, or Missing. Order: measured, critical feature, context."""
    feat = target.feature
    unc = target.uncertainty
    if feat and name in feat["parameters"] and feat["parameters"][name] is not None:
        return Value(feat["parameters"][name], unc)
    if not feat and name in target.part.get("parameters", {}) and target.part["parameters"][name] is not None:
        return Value(target.part["parameters"][name], unc)
    thread = _cf_thread(target)
    if name == "modeled_depth":
        return get("hole_depth", target, ctx)
    if name == "required_depth":
        v = (target.cf or {}).get("required_depth_mm")
        return (
            Value(v)
            if v is not None
            else Missing("functional depth not given", "critical_features[].required_depth_mm")
        )
    if name in ("thread_length", "thread_size", "thread_designation", "thread_type"):
        if not thread:
            return Missing("no thread declared on the critical feature", "critical_features[].thread")
        key = {
            "thread_length": "depth_mm",
            "thread_size": "spec",
            "thread_designation": "spec",
            "thread_type": "type",
        }[name]
        v = thread.get(key)
        return (
            Value(v)
            if v is not None
            else Missing(f"thread {key} not given", f"critical_features[].thread.{key}")
        )
    if name == "unthreaded_length_beyond_thread":
        depth, tl = get("hole_depth", target, ctx), get("thread_length", target, ctx)
        if isinstance(depth, Missing):
            return depth
        if isinstance(tl, Missing):
            return tl
        return Value(depth.value - tl.value, depth.uncertainty)
    if name == "distinct_thread_size_count":
        return Value(len({cf["thread"]["spec"] for cf in ctx.critical_features.values() if cf.get("thread")}))
    if name == "hardness":
        v = ctx.material.get("hardness_hrc")
        return (
            Value(v)
            if v is not None
            else Missing("material hardness not given", "context.material.hardness_hrc")
        )
    if name == "roughness_ra":
        v = (target.cf or {}).get("surface_finish_ra_um")
        return Value(v) if v is not None else Missing("no surface finish on the critical feature")
    if name == "tolerance_plus_minus":
        v = ctx.general_tolerance_mm
        return Value(v) if v is not None else Missing("no general tolerance stated")
    if name in ("tool_diameter", "cutter_diameter") and feat:
        return _tool_for(target, ctx)
    if name == "nearest_standard_tool_radius" and feat:
        return _nearest_tool_radius(target, ctx)
    return Missing(f"{name} not measured")


# Parameters `get` can produce without a geometry recognizer (used by coverage).
DERIVED = {
    "modeled_depth": ["hole_depth"],
    "required_depth": [],
    "thread_length": [],
    "thread_size": [],
    "thread_designation": [],
    "thread_type": [],
    "unthreaded_length_beyond_thread": ["hole_depth"],
    "distinct_thread_size_count": [],
    "hardness": [],
    "roughness_ra": [],
    "tolerance_plus_minus": [],
    "tool_diameter": [],
    "cutter_diameter": [],
    "nearest_standard_tool_radius": ["corner_radius"],
}


def thread_nominal_mm(spec: str):
    """Nominal major diameter of a thread designation (metric, numbered or fractional unified), or None."""
    s = spec.strip().upper()
    if m := re.match(r"^M(\d+(?:\.\d+)?)", s):
        return float(m.group(1))
    if m := re.match(r"^#(\d+)", s):
        return round((0.060 + 0.013 * int(m.group(1))) * 25.4, 3)
    if m := re.match(r"^(\d+)/(\d+)", s):
        return round(int(m.group(1)) / int(m.group(2)) * 25.4, 3)
    return None
