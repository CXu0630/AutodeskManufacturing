"""Validator adapter on the sample parts. Run: cd manusense-gui/app && ../.venv/bin/python -m pytest test_checks.py"""
from backend import checks, geometry, stub
from backend.samples import SAMPLES
from backend.shop import new_shop


def test_motor_plate():
    code = SAMPLES["motor_plate"]["code"]
    res = checks.check(code, new_shop(), "Aluminum 6061", lambda n: stub.param_line(code, n))
    by_rule = {i["check"]: i for i in res["issues"]}
    assert by_rule["F-02.1"]["severity"] == "high"                      # blocking shall-fail
    assert "(4 places)" in by_rule["F-02.1"]["title"]                   # four slot corners, one card
    faces = geometry.run_cadquery(code).faces
    pin = faces[by_rule["H-04"]["face_ids"][0]]                         # validator face index = GUI face index
    assert pin.kind == "CYLINDER" and abs(pin.radius - 0.6) < 1e-6


def test_entrypoint():
    assert checks.entrypoint("result = 1\n") == "result"
    assert checks.entrypoint("part = 1\nresult = 2\n") == "part"
