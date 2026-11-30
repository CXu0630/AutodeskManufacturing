"""Ruleset loading, applicability filtering and threshold overrides. Never edits the ruleset files."""

import copy
import json
from functools import cache
from pathlib import Path

import jsonschema

from . import contracts

_BUNDLED = Path(__file__).resolve().parent / "_data" / "rules"  # see contracts.SCHEMA_DIR
RULES_DIR = _BUNDLED if _BUNDLED.is_dir() else Path(__file__).resolve().parents[2] / "rules"
RULESET_PATH = RULES_DIR / "cnc_milling_rules.yaml"


@cache
def _load(path: str) -> dict:
    doc = contracts.load(path)
    schema = json.loads((RULES_DIR / "cnc_milling_rules.schema.json").read_text(encoding="utf-8"))
    errors = list(
        jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).iter_errors(doc)
    )
    if errors:
        raise contracts.ContractError(f"{path} does not match the ruleset schema: {errors[0].message}")
    return doc


# The validator's reading of statements whose check field can't be used as written; the file stays untouched.
# F-03: "1.3 × the closest standard tool radius" is a clearance minimum, so `>=`, not `==` (D-60, ruleset R3).
READINGS = {"F-03": {"operator": ">="}}


def load(path=RULESET_PATH) -> dict:
    """Schema-validated ruleset with READINGS applied. Returns a copy, so callers may annotate rules."""
    doc = copy.deepcopy(_load(str(path)))
    for rule in doc["rules"]:
        rule["check"].update(READINGS.get(rule["id"], {}))
    return doc


def applicable(rules: list[dict], material_class: str, machine_config: str) -> list[dict]:
    """Statements whose applies_to covers this material class and machine. material_detail is checked per rule later."""
    return [
        r
        for r in rules
        if material_class in r["applies_to"]["materials"] and machine_config in r["applies_to"]["machines"]
    ]


def _kind(v) -> str:
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, list):
        return f"list of {len(v)}" if all(isinstance(x, (int, float)) for x in v) else "list"
    return type(v).__name__


def apply_overrides(rules: list[dict], paths: list) -> list[dict]:
    """Apply override/1 files in order. Each changed rule gets `_override` = {file, reason, original_value}."""
    by_id = {r["id"]: r for r in rules}
    known = {r["id"] for r in _load(str(RULESET_PATH))["rules"]}
    for path in paths:
        doc = contracts.load_validated(path, "override")
        for o in doc["overrides"]:
            if o["rule_id"] not in known:
                raise contracts.ContractError(f"{path}: unknown rule id {o['rule_id']}")
            rule = by_id.get(o["rule_id"])
            if rule is None:  # filtered out for this material / machine
                continue
            if o["field"] not in rule["check"]:
                raise contracts.ContractError(
                    f"{path}: {o['rule_id']} check has no field {o['field']!r} (kind {rule['check']['kind']})"
                )
            current = rule["check"][o["field"]]
            if _kind(o["value"]) != _kind(current):
                raise contracts.ContractError(
                    f"{path}: {o['rule_id']}.{o['field']} must stay a {_kind(current)}, got {o['value']!r}"
                )
            original = rule.get("_override", {}).get("original_value", current)
            rule["check"][o["field"]] = o["value"]
            rule["_override"] = {"file": str(path), "reason": o["reason"], "original_value": original}
    return rules
