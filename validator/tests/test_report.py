"""report.json / report.md / brief.json, and the iteration diff on a two-iteration regression."""

import copy
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from cnc_dfm import contracts
from cnc_dfm.report.diff import diff

ROOT = Path(__file__).resolve().parents[1]
BASE = contracts.load(ROOT / "fixtures/examples/validation_request.iter1.yaml")


def _cli(*args):
    p = subprocess.run(
        [sys.executable, "-m", "cnc_dfm.cli", *args], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert p.returncode == 0, p.stderr
    return p


def _run(tmp_path, request_id, iteration, params, previous=None):
    req = copy.deepcopy(BASE)
    req.update(request_id=request_id, iteration=iteration, previous_report=previous)
    req["model"]["parameters"] = params
    path = tmp_path / f"req{iteration}.yaml"
    path.write_text(yaml.safe_dump(req))
    _cli("run", "--request", str(path))
    _cli("report", "--request", str(path))
    out = ROOT / "runs" / request_id / f"iter-{iteration}"
    return {n: (out / n) for n in ("report.json", "brief.json", "report.md", "diff.json")}


@pytest.fixture(scope="module")
def two_iterations(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("loop")
    first = _run(tmp, "plate-regression", 1, {})
    second = _run(
        tmp,
        "plate-regression",
        2,
        {"corner_r": 1.6, "tap_x": -29.5},
        previous="runs/plate-regression/iter-1/report.json",
    )
    return first, second


def test_outputs_validate_and_are_deterministic(two_iterations, tmp_path):
    first, _ = two_iterations
    report = contracts.load_validated(first["report.json"], "report")
    brief = contracts.load_validated(first["brief.json"], "generator_brief")
    assert report["verdict"] == "changes_required" and brief["status"] == "changes_required"
    before = [first[n].read_bytes() for n in ("report.json", "brief.json", "report.md")]
    _run(tmp_path, "plate-regression", 1, {})
    assert before == [first[n].read_bytes() for n in ("report.json", "brief.json", "report.md")]


def test_brief_carries_what_and_why_not_how(two_iterations):
    brief = contracts.load(two_iterations[0]["brief.json"])
    assert any(s.startswith("Conflict:") for s in brief["pending_user"]["summary"])  # locked dowel vs H-03.1
    assert not any(i["rule"]["id"] == "H-03.1" for i in brief["issues"])  # never generator work
    f021 = next(i for i in brief["issues"] if i["rule"]["id"] == "F-02.1")
    assert f021["check"]["preferred_value"] == 0.794  # from F-02.2 (group collapse)
    assert {r["rule_id"] for r in f021["related_rules"]} >= {"F-01", "F-04"}
    assert all(isinstance(r["current_margin"], (int, float, type(None))) for r in f021["related_rules"])
    cf01 = next(c for c in brief["constraints"]["locked_features"] if c["cf_id"] == "CF-01")
    assert cf01["locked"] == {"hole_diameter": 3.0, "hole_depth": 32.0, "position": [30.0, 15.0, 40.0]}
    allowed = {
        "issue_id",
        "severity",
        "rule",
        "feature",
        "check",
        "related_rules",
        "touches_critical_feature",
        "constraints_on_fix",
    }
    assert all(set(i) == allowed for i in brief["issues"])  # no fix strategy field


def test_report_md_is_scannable(two_iterations):
    md = two_iterations[0]["report.md"].read_text()
    lines = md.splitlines()
    assert lines[0].startswith("# DFM report") and lines[2].startswith("**Verdict:")
    order = [
        "## Issues to fix",
        "## Critical features",
        "## Decisions for you",
        "## Agent overrides",
        "## Assumption-based rules",
        "## Not checked",
    ]
    assert [md.index(h) for h in order] == sorted(md.index(h) for h in order)
    assert "{" not in md and '"rule_id"' not in md


def test_two_iteration_diff(two_iterations):
    _, second = two_iterations
    d = contracts.load_validated(second["diff.json"], "diff")
    assert any(x.startswith("F-02.1@") for x in d["resolved"])  # the corners were fixed
    assert any(x.startswith("W-01.1@") for x in d["persisting"])
    assert d["new"] == ["F-07@pocket@0,0,30"]  # the fix lets F-07 apply, and it fails
    assert (
        sum(x.startswith("F-04@") for x in d["persisting"]) == 4
    )  # corners keep their fingerprint as r grows
    (reg,) = d["critical_regressions"]
    assert (reg["cf_id"], reg["kind"], reg["parameter"]) == ("CF-02", "locked_parameter_changed", "position")
    report = contracts.load(second["report.json"])
    assert report["regressions"] is True and report["verdict"] == "changes_required"
    brief = contracts.load(second["brief.json"])
    assert any(g.startswith("restore CF-02") for g in brief["constraints"]["global"])
    assert "Critical regression" in second["report.md"].read_text()


def _report(issue_ids, cfs=()):
    return {
        "request_id": "r",
        "iteration": 1,
        "issues": [{"issue_id": i} for i in issue_ids],
        "critical_features": list(cfs),
    }


def test_fingerprint_moves_one_cell_and_ambiguity():
    prev = _report(["F-01@internal_vertical_corner@10,0,5", "W-01.1@wall@0,24,35"])
    cur = _report(["F-01@internal_vertical_corner@11,0,5", "W-01.1@wall@0,25,35", "W-01.1@wall@1,23,35"])
    cur["iteration"] = 2
    d = diff(prev, cur, grid=1.0)
    assert d["persisting"] == ["F-01@internal_vertical_corner@11,0,5"]
    assert d["ambiguities"][0]["previous_issue_id"] == "W-01.1@wall@0,24,35"
    assert d["resolved"] == ["W-01.1@wall@0,24,35"] and len(d["new"]) == 2


def test_binding_lost_and_no_progress():
    cf = {
        "cf_id": "CF-01",
        "name": "b",
        "binding": "bound",
        "feature_id": "hole-00000000",
        "issue_ids": [],
        "user_item_ids": [],
        "locked_values": {"hole_diameter": 3.0},
    }
    lost = dict(cf, binding="not_found", feature_id=None, locked_values={})
    prev, cur = _report(["H-04@CF-01"], [cf]), _report(["H-04@CF-01"], [lost])
    cur["iteration"] = 2
    d = diff(prev, cur)
    assert d["critical_regressions"][0]["kind"] == "binding_lost" and d["no_progress"] is True


def test_locked_value_within_tolerance_is_not_a_regression():
    cf = {
        "cf_id": "CF-01",
        "name": "b",
        "binding": "bound",
        "feature_id": "hole-00000000",
        "issue_ids": [],
        "user_item_ids": [],
        "locked_values": {"hole_diameter": 22.0},
    }
    moved = dict(cf, locked_values={"hole_diameter": 22.02})
    tol = {"CF-01": [{"parameter": "hole_diameter", "nominal": 22.0, "upper": 0.021, "lower": -0.021}]}
    cur = _report([], [moved])
    cur["iteration"] = 2
    assert diff(_report([], [cf]), cur, tolerances=tol)["critical_regressions"] == []  # within ±0.021
    assert diff(_report([], [cf]), cur)["critical_regressions"]  # beyond the 0.01 mm default (D-47)
