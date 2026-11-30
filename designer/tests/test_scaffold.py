"""Scaffold tests against the validator's golden regression case (sensor plate, two locked critical features)."""

from pathlib import Path

import pytest
from cnc_dfm import contracts

from dfm_designer import guard
from dfm_designer import request as req_io
from dfm_designer.brief import load_brief, work_list
from dfm_designer.model import current_parameters, entrypoint_defaults
from dfm_designer.proposal import Change, CodeEdit, Proposal
from dfm_designer.proposer import NoChangeProposer

VALIDATOR = Path(__file__).resolve().parents[2] / "validator"
GOLDEN = VALIDATOR / "fixtures" / "golden" / "regression_new_issue"
SOURCE = (VALIDATOR / "fixtures" / "models" / "sensor_plate.py").read_text(encoding="utf-8")

# A fix no existing parameter expresses: the pocket length is a literal, so the edit makes it a parameter.
EDITED = SOURCE.replace("tap_x=-30.0):", "tap_x=-30.0, pocket_l=40.0):").replace(
    ".rect(40, pocket_w)", ".rect(pocket_l, pocket_w)"
)


@pytest.fixture
def request_():
    return contracts.load_validated(GOLDEN / "request.yaml", "validation_request")


@pytest.fixture
def work():
    return work_list(load_brief(GOLDEN / "expected" / "iter-1" / "brief.json"))


@pytest.fixture
def params(request_):
    return current_parameters(request_, VALIDATOR)


def issue(work, rule="F-02.1"):
    return next(i for i in work.issues if i["rule"]["id"] == rule)["issue_id"]


def run_guard(prop, work, params, source=SOURCE):
    guard.check(prop, work, params, source, "build")


# --- reading ---------------------------------------------------------------------------------------------------


def test_work_list(work):
    assert work.actionable
    assert work.locked_parameters == {"dowel_d", "dowel_depth", "tap_depth"}
    assert work.issues[0]["severity"] == "blocking"
    assert not hasattr(work, "pending_user")


def test_parameters_read_without_executing(params):
    assert params["corner_r"] == 0.3
    assert params["pocket_w"] == 48.52


def test_entrypoint_missing():
    with pytest.raises(ValueError):
        entrypoint_defaults("result = 1\n", "build")


# --- parameter mode --------------------------------------------------------------------------------------------


def test_guard_accepts_parameter_change(request_, work, params):
    run_guard(Proposal(request_["request_id"], 1, changes=[Change("corner_r", 0.3, 1.6, [issue(work)], "x")]), work, params)


@pytest.mark.parametrize(
    "change, message",
    [
        (Change("dowel_depth", 32.0, 30.0, ["ISSUE"], "x"), "locked"),
        (Change("not_a_param", 1, 2, ["ISSUE"], "x"), "not a parameter"),
        (Change("corner_r", 0.5, 1.6, ["ISSUE"], "x"), "model has 0.3"),
        (Change("corner_r", 0.3, 1.6, [], "x"), "cites no brief issue"),
        (Change("corner_r", 0.3, 1.6, ["made-up"], "x"), "not in the brief"),
    ],
)
def test_guard_rejects_parameter_change(request_, work, params, change, message):
    change.issue_ids = [issue(work) if i == "ISSUE" else i for i in change.issue_ids]
    with pytest.raises(guard.GuardError, match=message):
        run_guard(Proposal(request_["request_id"], 1, changes=[change]), work, params)


def test_next_request_parameters_only(request_, work):
    prop = Proposal(request_["request_id"], 1, changes=[Change("corner_r", 0.3, 1.6, [issue(work)], "x")])
    nxt, source = req_io.next_request(request_, prop)
    assert source is None
    assert nxt["iteration"] == 2
    assert nxt["previous_report"] == "runs/golden-regression_new_issue/iter-1/report.json"
    assert nxt["model"]["parameters"] == {"corner_r": 1.6}
    assert nxt["model"]["path"] == request_["model"]["path"]
    assert request_["iteration"] == 1  # input untouched


def test_no_change_proposer(request_, work, params):
    prop = NoChangeProposer().propose(request_, work, params, SOURCE)
    assert prop.empty and len(prop.unresolved) == len(work.issues)
    run_guard(prop, work, params)


# --- code-edit mode --------------------------------------------------------------------------------------------


def edit_proposal(request_, work, source=EDITED, changes=()):
    return Proposal(request_["request_id"], 1, changes=list(changes),
                    code_edit=CodeEdit(source, [issue(work, "W-01.1")], "pocket length as a parameter"))


def test_guard_accepts_code_edit_with_new_parameter(request_, work, params):
    prop = edit_proposal(request_, work, changes=[Change("pocket_l", None, 38.0, [issue(work, "W-01.1")], "x")])
    run_guard(prop, work, params)


@pytest.mark.parametrize(
    "source, message",
    [
        (SOURCE, "source unchanged"),
        (EDITED + "\ndef broken(:\n", "does not parse"),
        (EDITED.replace("def build(", "def make("), "entrypoint 'build' not found"),
        (EDITED.replace("dowel_depth=32.0", "dowel_depth=30.0"), "changes the default of locked parameter dowel_depth"),
        (EDITED.replace("dowel_depth=32.0, ", ""), "removes locked parameter dowel_depth"),
    ],
)
def test_guard_rejects_code_edit(request_, work, params, source, message):
    with pytest.raises(guard.GuardError, match=message):
        run_guard(edit_proposal(request_, work, source), work, params)


def test_guard_new_parameter_needs_old_none(request_, work, params):
    prop = edit_proposal(request_, work, changes=[Change("pocket_l", 40.0, 38.0, [issue(work, "W-01.1")], "x")])
    with pytest.raises(guard.GuardError, match="old must be None"):
        run_guard(prop, work, params)


def test_proposal_json_shows_diff(request_, work):
    d = edit_proposal(request_, work).to_dict(SOURCE, "fixtures/models/sensor_plate.py")
    assert "source" not in d["code_edit"]
    assert "+    pocket = (" not in d["code_edit"]["diff"]  # only changed lines
    assert "-        cq.Workplane(\"XY\").workplane(offset=30).rect(40, pocket_w)" in d["code_edit"]["diff"]


def test_code_edit_written_and_builds(request_, work, tmp_path, monkeypatch):
    from cnc_dfm.geometry import loader

    prop = edit_proposal(request_, work, changes=[Change("pocket_l", None, 38.0, [issue(work, "W-01.1")], "x")])
    nxt, source = req_io.next_request(request_, prop)
    assert nxt["model"]["path"] == "runs/golden-regression_new_issue/iter-2/model.py"
    assert nxt["model"]["parameters"] == {"pocket_l": 38.0}

    monkeypatch.chdir(tmp_path)
    req_io.write(nxt, source, Path("next.yaml"))
    assert Path(nxt["model"]["path"]).read_text(encoding="utf-8") == EDITED
    assert contracts.load_validated("next.yaml", "validation_request") == nxt
    shape, _, _ = loader.load(nxt["model"], 120)  # the validator's own loader builds the edited model
    bb = shape.BoundingBox()
    assert (round(bb.xlen), round(bb.ylen)) == (80, 50)


def test_module_level_script_is_code_edit_only():
    from dfm_designer.model import entrypoint_defaults

    assert entrypoint_defaults("import cadquery as cq\nW = 5\nresult = cq.Workplane().box(W, W, W)\n", "result") == {}
