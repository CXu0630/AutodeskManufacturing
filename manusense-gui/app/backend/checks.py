"""Manufacturability checks from the team validator (validator/, package cnc_dfm), in the UI's issue JSON.

Runs the validator's deterministic steps (probe, evaluate, report; no agent review) in this process, as
the designer agent's evaluate_candidate does. The validator builds the part itself in a subprocess.
Its report is the source of truth; this module only adapts it (docs/conflicts.md C-19).
"""
from __future__ import annotations

import ast
import hashlib
import os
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


def validate(code: str, shop: dict, material: str, tmp: Path, review: bool = False) -> dict:
    """One validator iteration on the part, with files in tmp (kept while the caller works in it).

    {"request", "inventory", "report", "brief"}; raises ModelError if the part doesn't build.
    review=True adds the validator's LLM review step (cnc_dfm_review, on PROVIDER; slow, paid).
    """
    model, prof = tmp / "part.py", tmp / "shop.yaml"
    model.write_text(code, encoding="utf-8")
    prof.write_text(yaml.safe_dump(shop_profile(shop, material), sort_keys=False), encoding="utf-8")
    req = contracts.validate({
        "schema": "validation_request/1", "request_id": "gui-" + hashlib.sha1(code.encode()).hexdigest()[:12],
        "iteration": 1, "previous_report": None,
        "model": {"path": str(model), "entrypoint": entrypoint(code), "parameters": {}, "units": "mm"},
        "context": {"shop_profile": str(prof), "material": {"class": "metal", "detail": material},
                    "machine": {"name": shop["machine"]}},
        "critical_features": [],
    }, "validation_request", "GUI request")
    ctx = vrequest.resolve(req)
    inv = probe(req, ctx)
    results = evaluate_request(req, ctx, inv)
    rev = None
    if review:
        # needs `validator[review]` and the provider's key
        from cnc_dfm_review import review as llm_review

        rev = llm_review(req, ctx, inv, results, provider=PROVIDER)
    report, brief, _ = build_report(req, ctx, inv, results, rev, None)
    return {"request": req, "inventory": inv, "report": report, "brief": brief}


def check(code: str, shop: dict, material: str, code_line, review: bool = False) -> dict:
    """{"issues": [...UI issues], "verdict", "user_items": [summaries]} or {"error": message}.

    code_line(name) -> line number of a model parameter, for the UI's "Code line N".
    """
    with tempfile.TemporaryDirectory() as tmp:
        try:
            run = validate(code, shop, material, Path(tmp), review)
        except ModelError as e:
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
    }
