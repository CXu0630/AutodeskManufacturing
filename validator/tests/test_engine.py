"""Ruleset loading and overrides, context resolution, triage and verdict, CLI determinism, coverage."""

import copy
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from conftest import ALL_RULES, RULES, make_ctx, make_feature, make_inventory

from cnc_dfm import contracts, plan, request, ruleset, triage
from cnc_dfm.evaluate import evaluate_all

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "fixtures" / "examples"


# ruleset ------------------------------------------------------------------------------------------------


def test_filter_matches_readme_example():
    rules = ruleset.applicable(ALL_RULES, "metal", "3-axis")
    assert len(rules) == 86 and sum(r["ears"]["strength"] == "shall" for r in rules) == 21


def test_json_copy_holds_the_same_data():
    import json

    raw = ruleset._load(str(ruleset.RULESET_PATH))   # the file as written, before READINGS
    assert json.loads(json.dumps(raw, default=str)) == contracts.load(ROOT / "rules/cnc_milling_rules.json")


def test_readings_change_only_their_statements():
    raw, read = ruleset._load(str(ruleset.RULESET_PATH))["rules"], ruleset.load()["rules"]
    changed = {a["id"] for a, b in zip(raw, read, strict=True) if a != b}
    assert changed == set(ruleset.READINGS)
    assert next(r for r in read if r["id"] == "F-03")["check"]["operator"] == ">="


def _override(tmp_path, **o):
    path = tmp_path / "o.yaml"
    doc = {"schema": "override/1", "name": "t", "source": "test", "overrides": [{"reason": "test", **o}]}
    path.write_text(yaml.safe_dump(doc))
    return path


def test_override_applies_with_provenance(tmp_path):
    rules = ruleset.apply_overrides(
        copy.deepcopy(ALL_RULES), [_override(tmp_path, rule_id="F-02.1", field="value", value=0.25)]
    )
    rule = next(r for r in rules if r["id"] == "F-02.1")
    assert rule["check"]["value"] == 0.25
    assert rule["_override"]["original_value"] == 0.381
    assert RULES["F-02.1"]["check"]["value"] == 0.381  # the loaded ruleset is untouched
    out = evaluate_all(
        [rule], make_inventory([make_feature("internal_vertical_corner", corner_radius=0.3)]), make_ctx()
    )
    assert out[0]["status"] == "pass" and out[0]["override_applied"].endswith("o.yaml")


@pytest.mark.parametrize("o,msg", [
    ({"rule_id": "F-99", "field": "value", "value": 1}, "unknown rule id"),
    ({"rule_id": "F-02.1", "field": "plus_minus", "value": 1}, "no field"),
    ({"rule_id": "S-01", "field": "value", "value": 5}, "must stay a list of 3"),
])  # fmt: skip
def test_bad_override_is_rejected(tmp_path, o, msg):
    with pytest.raises(contracts.ContractError, match=msg):
        ruleset.apply_overrides(copy.deepcopy(ALL_RULES), [_override(tmp_path, **o)])


# context resolution -------------------------------------------------------------------------------------


def test_shop_profile_fills_what_the_request_leaves_out():
    _, ctx = request.load(EX / "validation_request.iter1.yaml")
    assert ctx.machine["config"] == "3-axis" and ctx.machine["envelope_mm"] == [1016, 508, 635]
    assert ctx.machine["setups"] == ["+Z", "-Z"]  # request wins over the shop's six setups
    assert ctx.material["tags"] == ["aluminum"]
    assert ctx.thread_series and ctx.tools["drills_mm"]
    assert ctx.overrides == ["fixtures/examples/override.shop_a.yaml"]


def test_unknown_shop_machine_and_material_class_mismatch(tmp_path):
    req = contracts.load(EX / "validation_request.iter1.yaml")
    bad = copy.deepcopy(req)
    bad["context"]["machine"] = {"name": "nope"}
    with pytest.raises(contracts.ContractError, match="not in the shop profile"):
        request.resolve(bad)
    bad = copy.deepcopy(req)
    bad["context"]["material"] = {"class": "plastic", "detail": "6061-T6"}
    with pytest.raises(contracts.ContractError, match="shop profile"):
        request.resolve(bad)


# triage -------------------------------------------------------------------------------------------------


def _triage(features, rules, ctx=None, review=None, bindings=None):
    ctx = ctx or make_ctx()
    inv = make_inventory(features, bindings=bindings or [])
    results = {"results": evaluate_all(rules, inv, ctx)}
    return triage.triage(results, inv, ctx, rules, review)


def test_group_collapse_into_shall_issue():
    hole = make_feature("hole", hole_diameter=3.0, hole_depth=32)
    t = _triage([hole], [RULES["H-03.1"], RULES["H-03.2"]])
    assert [i["rule"]["id"] for i in t["issues"]] == ["H-03.1"]
    assert t["issues"][0]["check"]["preferred_value"] == 4
    assert t["issues"][0]["severity"] == "blocking"


def test_should_without_failing_shall_is_its_own_issue():
    hole = make_feature("hole", hole_diameter=3.0, hole_depth=20)
    t = _triage([hole], [RULES["H-03.1"], RULES["H-03.2"]])
    assert [(i["rule"]["id"], i["severity"]) for i in t["issues"]] == [("H-03.2", "minor")]


def _cf(locked):
    return {
        "id": "CF-01",
        "name": "dowel",
        "type": "hole",
        "function": "dowel",
        "locator": {"point_mm": [0, 0, 0]},
        "locked": locked,
        "model_parameters": ["d", "depth"],
    }


def test_conflict_when_every_check_parameter_is_locked():
    hole = make_feature("hole", cf="CF-01", hole_diameter=3.0, hole_depth=32)
    ctx = make_ctx(critical_features={"CF-01": _cf(["hole_diameter", "hole_depth", "position"])})
    binding = [
        {
            "cf_id": "CF-01",
            "status": "bound",
            "feature_id": hole["feature_id"],
            "candidates": [],
            "reason": "",
        }
    ]
    t = _triage([hole], [RULES["H-03.1"]], ctx, bindings=binding)
    assert t["issues"] == [] and [u["kind"] for u in t["user_items"]] == ["conflict"]
    assert t["verdict"] == "blocked_on_user"


def test_partly_locked_critical_feature_escalates_and_constrains():
    hole = make_feature("hole", cf="CF-01", hole_diameter=3.0, hole_depth=20)
    ctx = make_ctx(critical_features={"CF-01": _cf(["hole_depth"])})
    binding = [
        {
            "cf_id": "CF-01",
            "status": "bound",
            "feature_id": hole["feature_id"],
            "candidates": [],
            "reason": "",
        }
    ]
    t = _triage([hole], [RULES["H-03.2"]], ctx, bindings=binding)
    (issue,) = t["issues"]
    assert issue["severity"] == "major" and issue["touches_critical_feature"] == "CF-01"
    assert issue["issue_id"] == "H-03.2@CF-01"
    assert "keep hole_depth of CF-01 dowel unchanged" in issue["constraints_on_fix"]


def test_assumption_and_drawing_fails_go_to_the_user():
    gap = make_feature("opposing_pocket_walls", gap=1.0)
    ctx = make_ctx(general_tolerance_mm=0.05)
    t = _triage([gap], [RULES["P-07.3"], RULES["TOL-01.1"]], ctx)
    assert t["issues"] == [] and sorted(u["kind"] for u in t["user_items"]) == ["assumption", "drawing"]
    ctx.options = {**ctx.options, "assumption_policy": "enforce"}
    assert [i["rule"]["id"] for i in _triage([gap], [RULES["P-07.3"]], ctx)["issues"]] == ["P-07.3"]


def test_related_rules_carry_current_margins():
    c = make_feature("internal_vertical_corner", point=(1, 1, 1), corner_radius=0.3, pocket_depth=10)
    t = _triage([c], [RULES["F-01"], RULES["F-02.1"], RULES["F-04"]])
    f021 = next(i for i in t["issues"] if i["rule"]["id"] == "F-02.1")
    rel = {r["rule_id"]: r for r in f021["related_rules"]}
    assert rel["F-01"]["current_margin"] == pytest.approx(0.3) and rel["F-04"]["status"] == "fail"


def test_review_decisions_and_overrides():
    wall = make_feature("wall", unc=0.05, wall_thickness=0.74)
    rules = [RULES["W-01.1"]]
    ev = {"kind": "cross_check", "detail": "OCP distance 0.80"}
    review = {
        "decisions": [
            {
                "rule_id": "W-01.1",
                "feature_id": wall["feature_id"],
                "decision": "pass",
                "rationale": "measured 0.80 independently",
                "evidence": [ev],
            }
        ],
        "overrides": [],
        "cross_checks": [],
    }
    assert _triage([wall], rules)["verdict"] == "blocked_on_user"
    t = _triage([wall], rules, review=review)
    assert t["verdict"] == "pass" and t["results"][0]["reason"].startswith("agent review")


@pytest.mark.parametrize("features,rules,verdict", [
    ([make_feature("internal_vertical_corner", corner_radius=1.0)], ["F-01", "F-02.1"], "pass"),
    ([make_feature("internal_vertical_corner", corner_radius=1.0)], ["F-01", "F-05"], "pass_with_advisories"),
    ([make_feature("internal_vertical_corner", corner_radius=0.1)], ["F-02.1", "F-05"], "changes_required"),
])  # fmt: skip
def test_verdict(features, rules, verdict):
    assert _triage(features, [RULES[r] for r in rules])["verdict"] == verdict


def test_missing_inputs_grouped_per_rule():
    holes = [
        make_feature("hole", point=(x, 0, 0), hole_diameter=3, hole_depth=6, hole_type="blind")
        for x in (0, 10)
    ]
    for h in holes:
        h["selectors"].append("blind_hole")
    t = _triage(holes, [RULES["H-09"]])
    assert len(t["user_items"]) == 1 and t["user_items"][0]["kind"] == "missing_input"


# CLI, determinism, coverage -----------------------------------------------------------------------------


def _cli(*args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, "-m", "cnc_dfm.cli", *args], check=False, cwd=cwd, capture_output=True, text=True
    )


def test_evaluate_cli_is_byte_deterministic_and_valid(tmp_path):
    outs = []
    for _ in range(2):
        p = _cli(
            "evaluate",
            "--request",
            "fixtures/examples/validation_request.iter1.yaml",
            "--features",
            "fixtures/examples/feature_inventory.plate.json",
        )
        assert p.returncode == 0, p.stderr
        outs.append((ROOT / p.stdout.strip()).read_bytes())
    assert outs[0] == outs[1]
    contracts.validate(contracts.load(ROOT / "runs/plate-001/iter-1/results.json"), "rule_results")


def test_coverage_accounts_for_every_statement(tmp_path):
    p = _cli("coverage", "--out", str(tmp_path / "coverage.md"))
    assert p.returncode == 0, p.stderr
    assert (plan.IMPLEMENT | set(plan.REVIEW_ONLY) | set(plan.BY_DESIGN)) == set(RULES)
    assert not plan.IMPLEMENT & set(plan.REVIEW_ONLY) and not plan.IMPLEMENT & set(plan.BY_DESIGN)


def test_rule_engine_never_imports_cadquery():
    code = (
        "import sys, cnc_dfm.cli, cnc_dfm.coverage, cnc_dfm.triage, cnc_dfm.evaluate; "
        "sys.exit('cadquery' in sys.modules or 'OCP' in sys.modules)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False, cwd=ROOT).returncode == 0
