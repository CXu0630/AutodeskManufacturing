"""Every schema is valid, every example validates, and schema vocabularies match the ruleset."""

import copy
import json
from pathlib import Path

import jsonschema
import pytest
import yaml
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = {
    p.name.removesuffix(".schema.json"): json.loads(p.read_text())
    for p in (ROOT / "schemas").glob("*.schema.json")
}
REGISTRY = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values())
EXAMPLES = sorted((ROOT / "fixtures" / "examples").glob("*.*"))
RULESET = yaml.safe_load((ROOT / "rules" / "cnc_milling_rules.yaml").read_text())


def load(path):
    return yaml.safe_load(path.read_text()) if path.suffix == ".yaml" else json.loads(path.read_text())


def validator(name):
    return jsonschema.Draft202012Validator(
        SCHEMAS[name], registry=REGISTRY, format_checker=jsonschema.FormatChecker()
    )


def errors(name, doc):
    return [f"{'/'.join(map(str, e.absolute_path))}: {e.message}" for e in validator(name).iter_errors(doc)]


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_schema_is_valid(name):
    jsonschema.Draft202012Validator.check_schema(SCHEMAS[name])


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_example_validates(path):
    name = path.name.split(".")[0]  # <schema>.<case>.<ext>
    assert name in SCHEMAS, f"no schema for {path.name}"
    assert errors(name, load(path)) == []


def test_every_contract_has_an_example():
    covered = {p.name.split(".")[0] for p in EXAMPLES}
    assert set(SCHEMAS) - {"common"} <= covered


def test_brief_example_has_conflict_pending_user_and_related_rules():
    brief = load(ROOT / "fixtures/examples/generator_brief.conflict.json")
    assert brief["pending_user"]["count"] > 0
    assert any(s.startswith("Conflict:") for s in brief["pending_user"]["summary"])
    assert any(i["related_rules"] for i in brief["issues"])
    assert brief["constraints"]["locked_features"]


def _rule_params(check, out):
    for k in ("parameter", "numerator", "denominator", "left", "right"):
        if isinstance(check.get(k), str) and check[k].isidentifier():
            out.add(check[k])
    for sub in check.get("checks", []):
        _rule_params(sub, out)
    return out


def test_vocabularies_match_ruleset():
    defs = SCHEMAS["common"]["$defs"]
    rules = RULESET["rules"]
    assert set(defs["feature_selector"]["enum"]) == {r["feature"] for r in rules}
    params = set()
    for r in rules:
        _rule_params(r["check"], params)
    assert set(defs["parameter_name"]["enum"]) == params | {"position"}
    assert set(defs["check_item"]["enum"]) == {r["check"]["item"] for r in rules if "item" in r["check"]}
    assert defs["material_class"]["enum"] == RULESET["ruleset"]["enums"]["materials"]
    assert defs["machine_config"]["enum"] == RULESET["ruleset"]["enums"]["machines"]


# A few contract invariants from docs/validator.md that the schemas must enforce.


def test_iteration_two_requires_previous_report():
    req = load(ROOT / "fixtures/examples/validation_request.iter2.yaml")
    req["previous_report"] = None
    assert errors("validation_request", req)


def test_not_evaluated_requires_reason():
    doc = load(ROOT / "fixtures/examples/rule_results.plate.json")
    bad = copy.deepcopy(doc)
    next(r for r in bad["results"] if r["status"] == "not_evaluated")["reason"] = ""
    assert errors("rule_results", bad)


def test_missing_inputs_cannot_pass():
    doc = load(ROOT / "fixtures/examples/rule_results.plate.json")
    bad = copy.deepcopy(doc)
    next(r for r in bad["results"] if r["missing_inputs"])["status"] = "pass"
    assert errors("rule_results", bad)


def test_override_needs_evidence_and_review_needs_two_cross_checks():
    doc = load(ROOT / "fixtures/examples/review.plate.json")
    bad = copy.deepcopy(doc)
    bad["cross_checks"] = bad["cross_checks"][:1]
    assert errors("review", bad)
    bad = copy.deepcopy(doc)
    bad["overrides"] = [
        {
            "rule_id": "W-01.1",
            "feature_id": None,
            "from": "fail",
            "to": "pass",
            "reason": "looks fine",
            "evidence": [],
        }
    ]
    assert errors("review", bad)


def test_locked_uses_ruleset_parameter_names():
    req = load(ROOT / "fixtures/examples/validation_request.iter1.yaml")
    req["critical_features"][0]["locked"] = ["diameter"]
    assert errors("validation_request", req)


def test_clean_brief_has_no_issues():
    brief = load(ROOT / "fixtures/examples/generator_brief.conflict.json")
    brief["status"] = "clean"
    assert errors("generator_brief", brief)
