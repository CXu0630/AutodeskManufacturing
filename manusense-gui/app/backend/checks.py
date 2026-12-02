"""Manufacturability checks from the team validator (validator/, package cnc_dfm), in the UI's issue JSON.

Runs the validator's deterministic steps (probe, evaluate, report; no agent review) in this process, as
the designer agent's evaluate_candidate does. The validator builds the part itself in a subprocess.
Its report is the source of truth; this module only adapts it (docs/conflicts.md C-19).
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import math
import re
import sys
import tempfile
import time
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

import yaml
from cnc_dfm import contracts
from cnc_dfm import request as vrequest
from cnc_dfm.evaluate import evaluate_request
from cnc_dfm.geometry.loader import ModelError
from cnc_dfm.geometry.probe import probe
from cnc_dfm.report import build as build_report

from .shop import end_mills

SHOPS = Path(__file__).resolve().parents[3] / "shops"   # shared shop profiles (docs/shop-profile.md)
RULES = SHOPS.parent / "validator" / "rules" / "cnc_milling_rules.yaml"
SEVERITY = {"blocking": "high", "major": "medium", "minor": "medium"}   # the UI styles only high and medium
TOO = {">=": "too small", ">": "too small", "<=": "too large", "<": "too large"}


def entrypoint(code: str) -> str:
    """The variable geometry.py reads: `part`, else `result` (conflicts C-17, C-18)."""
    names = set()
    try:
        for node in ast.parse(code).body:
            if isinstance(node, ast.Assign):
                names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
    except SyntaxError:
        pass
    return "part" if "part" in names or "result" not in names else "result"


def _tags(material: str) -> list[str]:
    m = material.lower()
    return (["aluminum"] if "alumin" in m else ["stainless_steel"] if "stainless" in m else ["mild_steel"] if "steel" in m
            else ["pom"] if "delrin" in m or "pom" in m or "acetal" in m else [])


def _class(material: str) -> str:
    return "plastic" if _tags(material) == ["pom"] else "metal"


def machine_travel(shop: dict) -> tuple[str, list[float]] | None:
    """(machine name, travel x y z in mm) for the Machinist screen's choice, or None when unknown (auto-select)."""
    choice = shop.get("profile")
    if not choice:
        return (shop["machine"], shop["travel_mm"]) if shop.get("travel_mm") else None
    if choice.startswith("auto") or not (SHOPS / f"{choice}.yaml").exists():
        return None
    machines = contracts.load_validated(SHOPS / f"{choice}.yaml", "shop_profile")["machines"]
    m = next((m for m in machines if m["name"] == shop.get("machine")), machines[0])
    return (m["name"], m["envelope_mm"]) if m.get("envelope_mm") else None


# Machinist screen limit -> (rule ids it sets, the ruleset's value shown when unset). Only set limits are overridden.
LIMITS = {"min_wall_mm": (["W-01.1", "W-01.2", "H-06.1", "H-06.2"], 0.762), "min_drill_mm": (["H-04"], 3.0),
          "max_drill_depth_ratio": (["H-03.1"], 10)}


def limits() -> dict:
    """The ruleset's values behind the Machinist screen's limit fields."""
    return {k: v for k, (_, v) in LIMITS.items()}


def shop_profile(shop: dict, material: str, overrides: str | None = None) -> dict:
    """The Machinist screen's dict as shop_profile/1. Its limits become an override/1 file (path `overrides`)."""
    axes = int(shop.get("axes") or 3)
    return {
        "schema": "shop_profile/1",
        "name": shop["name"],
        "source": "Manu-Sense Machinist screen",
        "machines": [{"name": shop["machine"], "config": "3-axis" if axes <= 3 else "5-axis" if axes >= 5 else "3+2-axis"}],
        "tools": {"end_mills": [{"diameter_mm": t["d"], "reach_mm": t["reach"]} for t in end_mills(shop)],
                  **({"drills_mm": sorted(float(x) for x in shop["drills_mm"])} if shop.get("drills_mm") else {})},
        "materials": [{"name": material, "class": _class(material), "tags": _tags(material)}],
        **({"rule_overrides": [overrides]} if overrides else {}),
    }


def limit_overrides(shop: dict) -> dict | None:
    """override/1 for the limits the machinist set, or None."""
    out = [{"rule_id": r, "field": "value", "value": float(shop[k]), "reason": f"Machinist screen: {k} = {shop[k]:g}"}
           for k, (rules, _) in LIMITS.items() if shop.get(k) not in (None, "") for r in rules]
    return {"schema": "override/1", "name": "machinist-limits", "source": "Manu-Sense Machinist screen",
            "overrides": out} if out else None


class ShopError(ValueError):
    """The chosen shop can't check this part (unknown profile, or no preset machine fits)."""


def _presets():
    """Gwen's preset tools (shops/presets/; a script folder, not a package)."""
    if str(SHOPS / "presets") not in sys.path:
        sys.path.insert(0, str(SHOPS / "presets"))
    import auto_select
    import compose
    import pipeline

    return auto_select, compose, pipeline


def profiles() -> list[dict]:
    """The Machinist screen's choices: each shops/*.yaml, and auto-selection from generic or one shop's presets."""
    out = []
    for f in sorted(SHOPS.glob("*.yaml")):
        p = contracts.load_validated(f, "shop_profile")
        t = p.get("tools") or {}
        out.append({"id": f.stem, "kind": "profile", "name": p["name"], "description": p.get("description", ""),
                    "machines": [m["name"] for m in p["machines"]],
                    # What the profile checks with, shown read-only on the Machinist screen (Dale: hidden before).
                    "details": {
                        "machines": [{"name": m["name"], "config": m.get("config"), "envelope_mm": m.get("envelope_mm")}
                                     for m in p["machines"]],
                        "end_mills": [{"d": e["diameter_mm"], "reach": e.get("reach_mm")} for e in t.get("end_mills") or []],
                        "drills_mm": t.get("drills_mm") or [],
                        "overrides": len(p.get("rule_overrides") or []),
                    }})
    _, compose, _ = _presets()
    out.append({"id": "auto", "kind": "auto", "name": "Auto-select (generic presets)",
                "description": "Machine and tool set picked for each part from typical catalog presets, not a real shop.",
                "machines": []})
    out += [{"id": f"auto:{s}", "kind": "auto", "name": f"Auto-select from {s} presets",
             "description": f"Machine and tool set picked for each part from {s}'s own presets.", "machines": []}
            for s in compose.shops()]
    return out


def _shop(shop: dict, material: str, req: dict, tmp: Path) -> tuple[str, str, str | None]:
    """(shop profile path, machine name, note for the designer) for the Machinist screen's choice.

    shop["profile"]: None = the form's own fields; "<stem>" = shops/<stem>.yaml; "auto" or "auto:<shop>" =
    shops/presets/auto_select on this part, as shops/presets/pipeline.py does (pre-select probe, then pick).
    """
    choice = shop.get("profile")
    if not choice:
        path, ov = tmp / "shop.yaml", limit_overrides(shop)
        if ov:
            (tmp / "limits.yaml").write_text(yaml.safe_dump(ov, sort_keys=False), encoding="utf-8")
        path.write_text(yaml.safe_dump(shop_profile(shop, material, str(tmp / "limits.yaml") if ov else None),
                                       sort_keys=False), encoding="utf-8")
        return str(path), shop["machine"], None
    if not choice.startswith("auto"):
        path = SHOPS / f"{choice}.yaml"
        if not path.exists():
            raise ShopError(f"no shop profile shops/{choice}.yaml")
        names = [m["name"] for m in contracts.load_validated(path, "shop_profile")["machines"]]
        return str(path), shop["machine"] if shop.get("machine") in names else names[0], None
    auto_select, compose, pipeline = _presets()
    pre = pipeline.preselect_request(req)
    picked = auto_select.select(probe(pre, vrequest.resolve(pre)), shop=choice.partition(":")[2] or None,
                                name=f"auto-{req['request_id']}")
    if not picked["machine"]:
        raise ShopError("No preset machine can take this part: " + "; ".join(picked["reasons"]))
    path = tmp / "shop.auto.yaml"
    path.write_text(compose.dump(picked["profile"]), encoding="utf-8")
    uncut = [f"{u['feature_id']} ({u['need']})" for u in picked["uncut"]]
    note = (f"Shop auto-selected: {picked['machine']} with tool set {picked['tool_set']}."
            + (f" No preset tool cuts: {'; '.join(uncut)}." if uncut else ""))
    return str(path), picked["machine"], note


def _num(v):
    return f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else ("—" if v is None else str(v))


# Ruleset vocabulary in plain words, for the cards (usability U4: "Yours flat, Shop limit conical_standard_drill_point").
WORDS = {"conical_standard_drill_point": "pointed drill-tip bottom", "flat": "flat", "principal_axis": "along X, Y or Z",
         "oblique": "at an angle", "wider_at_top": "walls sloping outward (draft)", "straight": "straight walls",
         "planar": "flat", "curved": "curved"}


def _word(v) -> str:
    return WORDS.get(v, str(v).replace("_", " ")) if isinstance(v, str) else _num(v)


@lru_cache(maxsize=1)
def _rules() -> dict[str, dict]:
    """Rule id -> the ruleset's rule (feature_label "Undercut", rationale, ...)."""
    rules = yaml.safe_load(RULES.read_text(encoding="utf-8"))
    return {r["id"]: r for r in (rules["rules"] if isinstance(rules, dict) else rules)}


def _label(rule_id: str) -> str:
    return (_rules().get(rule_id) or {}).get("feature_label") or ""


def _rationale(text: str | None) -> str:
    """The rule's reason; "As F-02.1." (the ruleset's shorthand) becomes F-02.1's own text."""
    m = re.fullmatch(r"As ([A-Z]-\d+(?:\.\d+)?)\.", (text or "").strip())
    return ((_rules().get(m[1]) or {}).get("rationale") or "") if m else (text or "")


def _mm(v: float, up: bool) -> str:
    """A target length, rounded to 0.05 mm in the safe direction."""
    v = math.ceil(v * 20 - 1e-9) / 20 if up else math.floor(v * 20 + 1e-9) / 20
    return f"{v:g} mm"


def _r20(v: float, up: bool) -> float:
    return math.ceil(v * 20 - 1e-9) / 20 if up else math.floor(v * 20 + 1e-9) / 20


def _target_opts(chk: dict, feat: dict) -> list[dict]:
    """For a ratio rule, the changes in mm that pass it, as options {param, sym, mm, note}: "corner radius ≥ 1.95"
    (the tool is fixed), or "pocket depth ≤ 2" / "corner radius ≥ 4". Usability U2: "≥ 1.3" was read as 1.3 mm."""
    num, _, den = (chk.get("parameter") or "").partition(" / ")
    m, v, op = chk.get("measured"), chk.get("required"), chk.get("operator") or ""
    if chk.get("kind") != "ratio" or not den or not isinstance(m, (int, float)) or not m or not v or op[:1] not in "<>":
        return []
    mp = feat.get("measured_parameters") or {}
    a, b = mp.get(num), mp.get(den)
    if not isinstance(a, (int, float)) and not isinstance(b, (int, float)):
        return []
    b = b if isinstance(b, (int, float)) else a / m
    a = a if isinstance(a, (int, float)) else m * b
    small = op.startswith("<")    # the ratio must come down
    out = [{"param": num, "sym": "≤" if small else "≥", "mm": _r20(v * b, not small),
            "note": f"the shop's tool is {'R' if 'radius' in den else 'Ø'}{round(b, 2):g} mm" if "tool" in den else None}]
    if "tool" not in den:
        out.append({"param": den, "sym": "≥" if small else "≤", "mm": _r20(a / v, small), "note": None})
    return out


def _fmt_opts(opts: list[dict]) -> str | None:
    return ", or ".join(f"{o['param'].replace('_', ' ')} {o['sym']} {o['mm']:g} mm" + (f" ({o['note']})" if o["note"] else "")
                        for o in opts) or None


def _bound(chk: dict) -> dict | None:
    """A threshold rule in mm as a bound {param, sym, mm}: '> 0.794' becomes '≥ 0.8' (a size that passes)."""
    op, v = chk.get("operator") or "", chk.get("required")
    if chk.get("kind") != "threshold" or (chk.get("unit") or "") != "mm" or not isinstance(v, (int, float)) or op[:1] not in "<>":
        return None
    up = op.startswith(">")
    strict = op in (">", "<")
    return {"param": chk.get("parameter"), "sym": "≥" if up else "≤",
            "mm": _r20(v + (0.05 if strict and up else -0.05 if strict else 0), up)}


def _issue(iss: dict, faces: dict[str, list[int]], code_line) -> dict:
    rule, feat, chk = iss["rule"], iss["feature"], iss["check"]
    kind = chk.get("kind")
    param = (chk.get("parameter") or "").replace("_", " ")
    ftype = feat["type"].replace("_", " ")
    label = _label(rule["id"]) or ftype.capitalize()
    unit = chk.get("unit") or ""
    measured, limit = _num(chk.get("measured")), f"{chk.get('operator') or ''} {_num(chk.get('required'))}".strip()
    if kind == "comparison" and chk.get("required") is None:   # W-01.3 "> W-01 minimum for material": no number to show
        right = ((_rules().get(rule["id"]) or {}).get("check") or {}).get("right") or "the limit"
        limit = f"{chk.get('operator') or ''} the {right.replace('_', ' ')}".strip()
    if kind == "absence":
        title, measured, limit = f"{label} found", "present", "none"
    elif kind == "enum_value":
        measured, limit = _word(chk.get("measured")), _word(chk.get("required"))
        title = f"{label}: {measured}, should be {limit}"
    else:
        title = f"{ftype.capitalize()}: {param} {TOO.get(chk.get('operator'), 'out of range')}".strip()
        if kind == "ratio":
            # A ratio is unitless: say what it is a multiple of, so "1.3" isn't read as mm.
            unit = "× " + param.split(" / ")[-1] if " / " in param else "(ratio)"
            if chk.get("measured") is None:
                measured = "∞ (sharp corner)" if param.endswith("corner radius") else "∞"
    face_ids = faces.get(feat["feature_id"], [])
    hint = (feat.get("model_parameters_hint") or [None])[0]
    return {
        "check": rule["id"],
        "severity": SEVERITY.get(iss["severity"], "medium"),
        "title": title,
        "face_ids": face_ids,
        "changes_face_ids": face_ids,
        "measured": {"value": measured, "unit": unit},
        "limit": {"value": limit, "unit": unit, "source": f"{rule['id']} ({rule['strength']}): {rule['source_value']}"},
        "explanation": f"{rule['ears_text']} {_rationale(rule.get('rationale'))}".strip(),
        "strength": rule["strength"],
        "target": _fmt_opts(_target_opts(chk, feat)),
        "target_opts": _target_opts(chk, feat),
        "bound": _bound(chk),
        "where": [p for p in [(feat.get("locator") or {}).get("point_mm")] if p],
        "explanation_machinist": f"{rule['id']} {rule['strength']}, {rule['rule_type']}: {param or label} {measured} "
                                 f"vs {limit} {unit}".rstrip() + (f", margin {_num(chk.get('margin'))}." if chk.get("margin") is not None else ".")
                                 + (f" Preferred {_num(chk['preferred_value'])} {unit}." if chk.get("preferred_value") is not None else ""),
        "code_line": code_line(hint) if hint else None,
        "suggested_fix": None,   # the validator says what and why, never how; fixes come from the designer agent
        "rule_issue_ids": [iss["issue_id"]],
    }


def validate(code: str, shop: dict, material: str, tmp: Path, review: bool = False, usage: dict | None = None,
             quantity: int | None = None, llm: dict | None = None) -> dict:
    """One validator iteration on the part, with files in tmp (kept while the caller works in it).

    {"request", "inventory", "report", "brief", "shop_note"}; raises ModelError if the part doesn't build,
    ShopError if the chosen shop can't check it.
    review=True adds the validator's LLM review step (cnc_dfm_review; slow, paid) on
    llm: {"provider", "client"} from the user's API keys (backend/keys.py).
    usage: optional dict that gets the review's provider, model, calls and token counts (backend/llm_usage.py).
    """
    model = tmp / "part.py"
    model.write_text(code, encoding="utf-8")
    req = {
        "schema": "validation_request/1", "request_id": "gui-" + hashlib.sha1(code.encode()).hexdigest()[:12],
        "iteration": 1, "previous_report": None,
        "model": {"path": str(model), "entrypoint": entrypoint(code), "parameters": {}, "units": "mm"},
        # Tags given here, so the designer's material needn't be named in the profile (FabriCAD's are German).
        "context": {"material": {"class": _class(material), "detail": material, "tags": _tags(material)},
                    "machine": {"config": "3-axis"}, "production_volume": quantity,
                    "blank": {"type": "stock"}},   # the shop cuts from bar or plate stock (as the quote prices it)
        "critical_features": [],
    }
    prof, machine, note = _shop(shop, material, req, tmp)
    req = copy.deepcopy(req)
    req["context"].update(shop_profile=prof, machine={"name": machine})
    req = contracts.validate(req, "validation_request", "GUI request")
    ctx = vrequest.resolve(req)
    inv = probe(req, ctx)
    results = evaluate_request(req, ctx, inv)
    rev = None
    if review:
        # needs `validator[review]` and the provider's key
        from cnc_dfm_review import review as llm_review

        provider, client = llm["provider"], llm["client"]
        if usage is not None:
            usage.update(provider=provider, model=review_model(provider))
        rev = llm_review(req, ctx, inv, results, provider=provider, client=client, usage=usage)
    report, brief, _ = build_report(req, ctx, inv, results, rev, None)
    return {"request": req, "inventory": inv, "report": report, "brief": brief, "shop_note": note}


def review_model(provider: str) -> str | None:
    """The model the validator review runs on a provider (its loop's default; the GUI passes none)."""
    if provider == "claude":
        from cnc_dfm_review.claude_loop import MODEL
    elif provider == "openai":
        from cnc_dfm_review.openai_loop import MODEL
    else:
        return None
    return MODEL


# Promoted from the validator's "needs a person" items: a measured fail it isn't sure of (low-confidence geometry)
# or one against a limit with no published source. They were buried in the list (usability U5: W-02's 50:1 wall).
_FAIL = re.compile(r"(?:script says fail\.|\(assumption[^)]*\):)\s*(.+?) (-?[\d.]+) is not (<=|>=|<|>) (-?[\d.]+)")


def _unconfirmed(item: dict, feats: dict[str, dict]) -> dict | None:
    m = _FAIL.search(item["summary"])
    rule = _rules().get(item["rule_id"])
    if not m or not rule:
        return None
    param, measured, op, required = m.groups()
    feat = feats.get(item.get("feature_id") or "") or {}
    ftype = (feat.get("type") or "part").replace("_", " ")
    unit = "" if " / " in param else "mm"
    why = ("The checker isn't sure of this measurement (low-confidence geometry): check it on the model."
           if item["kind"] != "assumption" else "This limit is an assumption with no published source: ask the shop.")
    ratio = " / " in param
    return {
        "check": rule["id"], "severity": "medium", "confidence": "low",
        "title": f"{ftype.capitalize()}: {param.replace('_', ' ')} {TOO.get(op, 'out of range')} (unconfirmed)",
        "face_ids": feat.get("faces") or [], "changes_face_ids": feat.get("faces") or [],
        "measured": {"value": measured, "unit": "× " + param.split(" / ")[-1].replace("_", " ") if ratio else unit},
        "limit": {"value": f"{op} {required}", "unit": "× " + param.split(" / ")[-1].replace("_", " ") if ratio else unit,
                  "source": f"{rule['id']} ({rule['ears']['strength']}): {rule.get('source_value')}"},
        "explanation": f"{rule['ears']['text']} {_rationale(rule.get('rationale'))} {why}".strip(),
        "explanation_machinist": f"{rule['id']} unconfirmed: {item['summary']}",
        "strength": rule["ears"]["strength"], "target": None, "target_opts": [], "bound": None,
        "where": [p for p in [(feat.get("location") or {}).get("point_mm")] if p],
        "code_line": None, "suggested_fix": None, "rule_issue_ids": [], "places": 1,
        "fix_hint": "Unconfirmed: check it on the model first. The agent doesn't take it; change it by hand if it's real.",
    }


SHOP_GAPS = {"H-01": "No standard drill sizes in the shop profile, so hole sizes aren't checked against the shop's drills",
             "S-03": "No standard stock sizes in the shop profile, so the part isn't checked against stock the shop buys"}


def _person_item(item: dict) -> dict | None:
    """A validator item that needs a person, in plain words and grouped: "shop" (the shop profile lacks a catalog:
    the machinist's to fill), or "judge" (design intent or a manual check). None for noise: a low-confidence
    measurement that passed."""
    s = item["summary"]
    if "script says pass" in s:
        return None
    rule = item.get("rule_id") or ""
    if item["kind"] == "missing_input":
        text = re.sub(r"^[A-Z]-[\d.]+:\s*", "", s)
        text = re.sub(r"\s*\(set [^)]*\)", "", text)
        text = SHOP_GAPS.get(rule, text[:1].upper() + text[1:])
        return {"group": "shop" if "shop_profile" in s else "judge", "rule": rule, "text": text}
    m = re.search(r"review-only \((?:manual: )?(.*?)\)(?:;|$)", s)
    text = m[1] if m else re.sub(r"^[A-Z]-[\d.]+:\s*", "", s)
    text = re.sub(r";?\s*(presence of \S+ is unknown \(no recognizer\)|no data field for callout \S+|script says \w+\.?)", "", text)
    return {"group": "judge", "rule": rule, "text": text[:1].upper() + text[1:].strip(" ;.")}


FEATURE_KINDS = {"hole": "hole", "partial_hole": "hole", "pocket": "pocket"}   # counted for "features removed"


@lru_cache(maxsize=1)
def _corner_floor() -> float:
    """The largest corner-radius limit in the ruleset (F-01, F-02.1, F-02.2 for metal): a radius above it clears them
    all, so a sharp corner gets one number to aim for instead of one rule at a time (round 3, R3-8)."""
    vals = [_bound({**r["check"], "required": r["check"].get("value")})["mm"] for r in _rules().values()
            if (r.get("check") or {}).get("parameter") == "corner_radius" and r["check"].get("kind") == "threshold"
            and "metal" in (r.get("applies_to") or {}).get("materials", [])]
    return max(vals) if vals else 0.0


def _combine(g: dict, small_r: float | None) -> None:
    """Targets of one feature's findings that agree with each other (round 3: "diameter ≥ 1.5" on one finding while
    the other needs ≥ 3): each option is raised (or lowered) to the strictest threshold of the same size."""
    cards = [g, *g["related"]]
    bounds: dict[tuple, float] = {}
    for c in cards:
        b = c.get("bound")
        if b:
            k = (b["param"], b["sym"])
            bounds[k] = max(bounds.get(k, b["mm"]), b["mm"]) if b["sym"] == "≥" else min(bounds.get(k, b["mm"]), b["mm"])
    for c in cards:
        opts = [dict(o) for o in c.get("target_opts") or []]
        for o in opts:
            k = (o["param"], o["sym"])
            if k in bounds:
                o["mm"] = max(o["mm"], bounds[k]) if o["sym"] == "≥" else min(o["mm"], bounds[k])
        c["target"] = _fmt_opts(opts) or c.get("target")
    # Corners: one radius that clears every corner limit, and the shop's smallest cutter.
    if g.get("bound") and g["bound"]["param"] == "corner_radius":
        need = max(_corner_floor(), small_r or 0)
        try:
            yours = float(g["measured"]["value"])
        except (TypeError, ValueError):
            yours = 0.0
        if yours < need:
            g["target"] = (f"corner radius ≥ {need:g} mm clears every corner-radius limit"
                           + (f" and the shop's smallest cutter (R{small_r:g})" if small_r else "")
                           + (f"; about R{_r20(1.3 * small_r, True):g} is easier to cut" if small_r else ""))


def _group(cards: list[dict], small_r: float | None = None) -> list[dict]:
    """One card per physical problem (usability U3): cards on the same faces (F-02.2, F-03 and F-04 on one set of
    pocket corners) become the most severe one, with the others under "related". Their targets are then combined."""
    out: list[dict] = []
    for c in sorted(cards, key=lambda c: c["severity"] != "high"):
        fs = set(c["face_ids"])
        g = next((g for g in out if fs and fs == set(g["face_ids"])), None)
        if g is None:
            out.append({**c, "related": []})
            continue
        g["related"].append({k: c.get(k) for k in ("check", "title", "severity", "measured", "limit", "explanation",
                                                   "strength", "target", "target_opts", "bound")})
        g["rule_issue_ids"] = g["rule_issue_ids"] + c["rule_issue_ids"]
    for g in out:
        _combine(g, small_r)
    return out


def _smallest_mill_r(shop: dict) -> float | None:
    """The checking shop's smallest end mill radius: the Custom form's, or the chosen profile's (None for auto)."""
    choice = shop.get("profile")
    if not choice:
        ds = [t["d"] for t in end_mills(shop)]
    elif choice.startswith("auto") or not (SHOPS / f"{choice}.yaml").exists():
        return None
    else:
        ds = [e["diameter_mm"] for e in (contracts.load_validated(SHOPS / f"{choice}.yaml", "shop_profile").get("tools") or {}).get("end_mills", [])]
    return min(ds) / 2 if ds else None


# The validator agent's reviews, per version of the part (code, shop, material, quantity): later checks of that
# version show the reviewed cards, and the designer agent works from the reviewed brief (backend/designer.py).
_REVIEWED: "OrderedDict[str, dict]" = OrderedDict()


def version(code: str, shop: dict, material: str, quantity: int | None) -> str:
    return hashlib.sha1(json.dumps([code, shop, material, quantity], sort_keys=True, default=str).encode()).hexdigest()


def reviewed(code: str, shop: dict, material: str, quantity: int | None) -> dict | None:
    """{"res": check() result, "brief", "report"} of this version's review, or None if it hasn't been reviewed."""
    return _REVIEWED.get(version(code, shop, material, quantity))


def check(code: str, shop: dict, material: str, code_line, review: bool = False, usage: dict | None = None,
          quantity: int | None = None, llm: dict | None = None) -> dict:
    """{"issues": [...UI issues], "verdict", "user_items": [summaries], "person_items", "feature_counts"} or
    {"error": message}. A reviewed version returns its review's result (review=True reviews it again).

    code_line(name) -> line number of a model parameter, for the UI's "Code line N".
    """
    ver = version(code, shop, material, quantity)
    if not review and ver in _REVIEWED:
        return copy.deepcopy(_REVIEWED[ver]["res"])
    with tempfile.TemporaryDirectory() as tmp:
        try:
            run = validate(code, shop, material, Path(tmp), review, usage, quantity, llm)
        except (ModelError, ShopError) as e:
            return {"error": str(e)}
    inv, report = run["inventory"], run["report"]
    faces = {f["feature_id"]: f.get("faces") or [] for f in inv["features"]}
    feats = {f["feature_id"]: f for f in inv["features"]}
    # One card per rule and measurement: four identical pocket corners are one finding in four places.
    cards: dict[tuple, dict] = {}
    for i in report["issues"]:
        card = _issue(i, faces, code_line)
        key = (card["check"], card["title"], card["measured"]["value"], card["limit"]["value"])
        if key in cards:
            prev = cards[key]
            prev["face_ids"] = prev["changes_face_ids"] = sorted(set(prev["face_ids"]) | set(card["face_ids"]))
            prev["places"] += 1
            prev["rule_issue_ids"].append(card["rule_issue_ids"][0])
            prev["where"] += card["where"]
        else:
            cards[key] = {**card, "places": 1}
    for c in cards.values():
        if c["places"] > 1:
            c["title"] += f" ({c['places']} places)"
    promoted, person = [], []
    for u in report["user_items"]:
        card = _unconfirmed(u, feats)
        if card:
            promoted.append(card)
        elif (p := _person_item(u)) and p["text"] not in {x["text"] for x in person}:
            person.append(p)
    counts: dict[str, int] = {}
    for f in inv["features"]:
        if f["type"] in FEATURE_KINDS:
            counts[FEATURE_KINDS[f["type"]]] = counts.get(FEATURE_KINDS[f["type"]], 0) + 1
    res = {
        "issues": _group(list(cards.values()) + promoted, _smallest_mill_r(shop)),
        "verdict": report["verdict"],
        "user_items": [u["summary"] for u in report["user_items"]],
        "person_items": person,
        "feature_counts": counts,
        "reviewed": review,
        "reviewed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime()) if review else None,   # with the zone
        "shop_note": run["shop_note"],
    }
    if review:
        _REVIEWED[ver] = {"res": copy.deepcopy(res), "brief": run["brief"], "report": report}
        while len(_REVIEWED) > 64:
            _REVIEWED.popitem(last=False)
    return res
