"""Validator adapter on the sample parts. Run: cd manusense-gui/app && ../.venv/bin/python -m pytest test_checks.py"""
from backend import checks, geometry, stub
from backend.samples import SAMPLES
from backend.shop import new_shop


def test_motor_plate():
    code = SAMPLES["motor_plate"]["code"]
    res = checks.check(code, new_shop(), "Aluminum 6061", lambda n: stub.param_line(code, n))
    # Cards and the findings folded into them (one card per feature, checks._group), with the card's faces.
    by_rule = {r["check"]: {**r, "face_ids": i["face_ids"]} for i in res["issues"] for r in [i, *i["related"]]}
    assert by_rule["F-02.1"]["severity"] == "high"                      # blocking shall-fail
    assert "(4 places)" in by_rule["F-02.1"]["title"]                   # four slot corners, one card
    faces = geometry.run_cadquery(code).faces
    pin = faces[by_rule["H-04"]["face_ids"][0]]                         # validator face index = GUI face index
    assert pin.kind == "CYLINDER" and abs(pin.radius - 0.6) < 1e-6


def test_entrypoint():
    assert checks.entrypoint("result = 1\n") == "result"
    assert checks.entrypoint("part = 1\nresult = 2\n") == "part"


def test_designer_tools_work_on_a_module_level_script(tmp_path):
    """The designer's own tools (edit the draft, re-run the validator) on a GUI script, which has no parameters."""
    from dfm_designer.brief import work_list
    from dfm_designer.workspace import Workspace

    code = SAMPLES["sensor_bracket"]["code"]
    import json

    run = checks.validate(code, new_shop(), "Aluminum 6061", tmp_path)
    it = tmp_path / "runs" / run["request"]["request_id"] / "iter-1"
    it.mkdir(parents=True)
    (it / "report.json").write_text(json.dumps(run["report"]))
    ws = Workspace(run["request"], work_list(run["brief"]), code, {}, tmp_path / "runs")
    ws.edit_source("CORNER_R = 0.5", "CORNER_R = 2.0")
    out = ws.evaluate_candidate(use_draft=True).text
    assert "F-02.2" in "".join(i["rule"]["id"] for i in run["brief"]["issues"]) and "resolved" in out


def test_fix_returns_the_guarded_code_edit(monkeypatch):
    """The GUI bridge with a scripted proposer: the code edit comes back as the new editor code."""
    from dfm_designer import proposer
    from dfm_designer.proposal import CodeEdit, Proposal

    from backend import designer

    class Scripted:
        def __init__(self, **_):
            pass

        def propose(self, req, work, params, source):
            ids = [i["issue_id"] for i in work.issues]
            return Proposal(req["request_id"], 1, code_edit=CodeEdit(source.replace("CORNER_R = 0.5", "CORNER_R = 2.0"),
                                                                    ids, "corners to an R2 tool radius"))

    monkeypatch.setitem(proposer.PROPOSERS, "openai", Scripted)
    code = SAMPLES["sensor_bracket"]["code"]
    out = designer.propose(code, new_shop(), "Aluminum 6061", "none given", llm={"provider": "openai", "client": None})
    assert "CORNER_R = 2.0" in out["code"] and "+CORNER_R = 2.0" in out["proposal"]["code_edit"]["diff"]
    after = checks.check(out["code"], new_shop(), "Aluminum 6061", lambda n: None)
    assert not any(i["check"] == "F-02.2" for i in after["issues"])


def test_shared_profiles_and_auto_select():
    code = SAMPLES["motor_plate"]["code"]
    ids = {p["id"] for p in checks.profiles()}
    assert {"fabricad", "cmu-techspark", "auto", "auto:cmu-techspark"} <= ids
    named = checks.check(code, {**new_shop(), "profile": "cmu-techspark", "machine": "techspark-haas-vf2"},
                         "Aluminum 6061", lambda n: None)
    assert any(i["check"] == "H-01" for i in named["issues"])        # the profile's drill catalog is used
    auto = checks.check(code, {**new_shop(), "profile": "auto:cmu-techspark"}, "Aluminum 6061", lambda n: None)
    assert auto["shop_note"].startswith("Shop auto-selected: techspark-")
    assert "error" in checks.check(code, {**new_shop(), "profile": "nope"}, "Aluminum 6061", lambda n: None)


def test_report_lists_user_items_and_person_items():
    """user_items: the validator's summaries; person_items: the same in plain words, grouped, out of the notice."""
    code = SAMPLES["motor_plate"]["code"]
    rep = stub.analyze(code, stub.load_part(code), new_shop())
    assert rep["user_items"] and all(isinstance(i, str) for i in rep["user_items"])
    groups = {p["group"] for p in rep["person_items"]}
    assert groups <= {"judge", "shop"} and "judge" in groups
    assert not any("review-only" in p["text"] or "(set " in p["text"] for p in rep["person_items"])
    assert "need a person" not in (rep["notice"] or "")
