"""Manufacturability checks from the team validator (validator/, package cnc_dfm), in the UI's issue JSON.

Runs the validator's deterministic steps (probe, evaluate, report; no agent review) in this process, as
the designer agent's evaluate_candidate does. The validator builds the part itself in a subprocess.
Its report is the source of truth; this module only adapts it (docs/conflicts.md C-19).
"""
from __future__ import annotations

import ast
import copy
import hashlib
import os
import sys
import tempfile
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
# LLM provider for both agents (validator review, designer): openai (OPENAI_API_KEY) or claude (ANTHROPIC_API_KEY).
PROVIDER = os.environ.get("DFM_PROVIDER", "openai")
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
    return ["aluminum"] if "alumin" in m else ["mild_steel"] if "steel" in m else []


def shop_profile(shop: dict, material: str) -> dict:
    """The Machinist screen's dict as shop_profile/1. Its limits (min_wall_mm, ...) are thresholds, which
    belong in rule overrides, not profiles (D-33), so the ruleset's own limits apply (frontend-requests §3)."""
    axes = int(shop.get("axes") or 3)
    mats = list(dict.fromkeys([shop["material"], material]))
    return {
        "schema": "shop_profile/1",
        "name": shop["name"],
        "source": "Manu-Sense Machinist screen",
        "machines": [{"name": shop["machine"], "config": "3-axis" if axes <= 3 else "5-axis" if axes >= 5 else "3+2-axis"}],
        "tools": {"end_mills": [{"diameter_mm": t["d"], "reach_mm": t["reach"]} for t in end_mills(shop)]},
        "materials": [{"name": m, "class": "metal", "tags": _tags(m)} for m in mats],
    }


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
        out.append({"id": f.stem, "kind": "profile", "name": p["name"], "description": p.get("description", ""),
                    "machines": [m["name"] for m in p["machines"]]})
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
        path = tmp / "shop.yaml"
        path.write_text(yaml.safe_dump(shop_profile(shop, material), sort_keys=False), encoding="utf-8")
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


def _issue(iss: dict, faces: dict[str, list[int]], code_line) -> dict:
    rule, feat, chk = iss["rule"], iss["feature"], iss["check"]
    param = (chk.get("parameter") or "").replace("_", " ")
    ftype = feat["type"].replace("_", " ")
    unit = chk.get("unit") or ""
    face_ids = faces.get(feat["feature_id"], [])
    hint = (feat.get("model_parameters_hint") or [None])[0]
    return {
        "check": rule["id"],
        "severity": SEVERITY.get(iss["severity"], "medium"),
        "title": f"{ftype.capitalize()}: {param} {TOO.get(chk.get('operator'), 'out of range')}".strip(),
        "face_ids": face_ids,
        "changes_face_ids": face_ids,
        "measured": {"value": _num(chk.get("measured")), "unit": unit},
        "limit": {"value": f"{chk.get('operator') or ''} {_num(chk.get('required'))}".strip(), "unit": unit,
                  "source": f"{rule['id']} ({rule['strength']}): {rule['source_value']}"},
        "explanation": f"{rule['ears_text']} {rule.get('rationale') or ''}".strip(),
        "explanation_machinist": f"{rule['id']} {rule['strength']}, {rule['rule_type']}: {param} {_num(chk.get('measured'))} "
                                 f"vs {chk.get('operator') or ''} {_num(chk.get('required'))} {unit}, margin {_num(chk.get('margin'))}."
                                 + (f" Preferred {_num(chk['preferred_value'])} {unit}." if chk.get("preferred_value") is not None else ""),
        "code_line": code_line(hint) if hint else None,
        "suggested_fix": None,   # the validator says what and why, never how; fixes come from the designer agent
        "rule_issue_ids": [iss["issue_id"]],
    }


def validate(code: str, shop: dict, material: str, tmp: Path, review: bool = False, usage: dict | None = None) -> dict:
    """One validator iteration on the part, with files in tmp (kept while the caller works in it).

    {"request", "inventory", "report", "brief", "shop_note"}; raises ModelError if the part doesn't build,
    ShopError if the chosen shop can't check it.
    review=True adds the validator's LLM review step (cnc_dfm_review, on PROVIDER; slow, paid).
    usage: optional dict that gets the review's provider, model, calls and token counts (backend/llm_usage.py).
    """
    model = tmp / "part.py"
    model.write_text(code, encoding="utf-8")
    req = {
        "schema": "validation_request/1", "request_id": "gui-" + hashlib.sha1(code.encode()).hexdigest()[:12],
        "iteration": 1, "previous_report": None,
        "model": {"path": str(model), "entrypoint": entrypoint(code), "parameters": {}, "units": "mm"},
        # Tags given here, so the designer's material needn't be named in the profile (FabriCAD's are German).
        "context": {"material": {"class": "metal", "detail": material, "tags": _tags(material)},
                    "machine": {"config": "3-axis"}},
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

        if usage is not None:
            usage.update(provider=PROVIDER, model=review_model())
        rev = llm_review(req, ctx, inv, results, provider=PROVIDER, usage=usage)
    report, brief, _ = build_report(req, ctx, inv, results, rev, None)
    return {"request": req, "inventory": inv, "report": report, "brief": brief, "shop_note": note}


def review_model() -> str | None:
    """The model the validator review runs on PROVIDER (its loop's default; the GUI passes none)."""
    if PROVIDER == "claude":
        from cnc_dfm_review.claude_loop import MODEL
    elif PROVIDER == "openai":
        from cnc_dfm_review.openai_loop import MODEL
    else:
        return None
    return MODEL


def check(code: str, shop: dict, material: str, code_line, review: bool = False, usage: dict | None = None) -> dict:
    """{"issues": [...UI issues], "verdict", "user_items": [summaries]} or {"error": message}.

    code_line(name) -> line number of a model parameter, for the UI's "Code line N".
    """
    with tempfile.TemporaryDirectory() as tmp:
        try:
            run = validate(code, shop, material, Path(tmp), review, usage)
        except (ModelError, ShopError) as e:
            return {"error": str(e)}
    inv, report = run["inventory"], run["report"]
    faces = {f["feature_id"]: f.get("faces") or [] for f in inv["features"]}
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
        else:
            cards[key] = {**card, "places": 1}
    for c in cards.values():
        if c["places"] > 1:
            c["title"] += f" ({c['places']} places)"
    return {
        "issues": list(cards.values()),
        "verdict": report["verdict"],
        "user_items": [u["summary"] for u in report["user_items"]],
        "reviewed": review,
        "shop_note": run["shop_note"],
    }
