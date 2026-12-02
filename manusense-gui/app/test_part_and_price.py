"""Whole-part checks, machinist limits, card keys and the shop quote, through /api/analyze (no LLM calls)."""
from pathlib import Path

from fastapi.testclient import TestClient

import api

client = TestClient(api.app)
PARTS = Path(__file__).resolve().parents[2] / "usability" / "test-parts"
BOX = "import cadquery as cq\npart = cq.Workplane().box({})\n"


def analyze(code, **kw):
    body = {"code": code, "shop": client.get("/api/shop/default").json(), **kw}
    return client.post("/api/analyze", json=body).json()["report"]


def checks(rep):   # cards and the findings folded into them
    return [r["check"] for i in rep["issues"] for r in [i, *i.get("related", [])]]


def test_two_solids_and_invalid_solid():
    two = "import cadquery as cq\npart = cq.Workplane().box(10,10,10).union(cq.Workplane().box(10,10,10).translate((30,0,0)))\n"
    edge = "import cadquery as cq\npart = cq.Workplane().box(10,10,10).union(cq.Workplane().box(10,10,10).translate((10,10,0)))\n"
    assert checks(analyze(two))[0] == "PART-01"
    assert "PART-02" in checks(analyze(edge))


def test_scale_machine_and_max_size():
    assert checks(analyze(BOX.format("0.06, 0.04, 0.008")))[0] == "PART-03"
    assert checks(analyze(BOX.format("2000, 20, 20")))[0] == "PART-04"
    rep = analyze(BOX.format("60, 40, 10"), envelope=[50, 40, 10])
    assert checks(rep) == ["PART-05"] and rep["issues"][0]["suggested_fix"] is None   # not the agent's work


def test_machinist_limit_overrides_the_rule():
    code = (PARTS / "04_small_deep_hole.py").read_text()
    assert "H-04" in checks(analyze(code))
    shop = {**client.get("/api/shop/default").json(), "min_drill_mm": 1.0}
    assert "H-04" not in checks(client.post("/api/analyze", json={"code": code, "shop": shop}).json()["report"])


def test_cards_of_one_rule_have_their_own_key_and_verdict():
    rep = analyze((PARTS / "04_small_deep_hole.py").read_text())
    h03 = [i for i in rep["issues"] if i["check"] == "H-03.1"]   # two holes, two cards of one rule
    assert len(h03) == 2 and h03[0]["key"] != h03[1]["key"]
    rep = analyze((PARTS / "04_small_deep_hole.py").read_text(), verdicts={h03[0]["key"]: "confirm"})
    assert [i["shop_verdict"] for i in rep["issues"] if i["check"] == "H-03.1"] == ["confirm", None]


def test_grouped_cards_targets_and_promoted_findings():
    rep = analyze((PARTS / "02_thin_wall.py").read_text())
    wall = next(i for i in rep["issues"] if i["check"] == "W-01.1")
    assert [r["check"] for r in wall["related"]] == ["W-02"]            # the 50:1 wall, promoted and folded in
    assert "unconfirmed" in wall["related"][0]["title"]
    holes = analyze((PARTS / "04_small_deep_hole.py").read_text())["issues"]
    assert holes[0]["target"].startswith("hole depth ≤ 20 mm") and holes[0]["where"]
    assert analyze((PARTS / "04_small_deep_hole.py").read_text())["feature_counts"] == {"hole": 2}


def test_quote_follows_quantity_and_shop_rates():
    code = (PARTS / "00_clean_plate.py").read_text()
    one, ten = analyze(code, quantity=1)["summary"], analyze(code, quantity=10)["summary"]
    assert one["est_cost_usd"] > 2 * ten["est_cost_usd"] and ten["quote"]["quantity"] == 10
    shop = {**client.get("/api/shop/default").json(), "labour_rate_usd_hr": 150}
    dear = client.post("/api/analyze", json={"code": code, "shop": shop, "quantity": 1}).json()["report"]["summary"]
    assert dear["est_cost_usd"] > one["est_cost_usd"]
    for m in ("Stainless 304", "Delrin (POM)"):
        assert analyze(code, material=m)["summary"]["est_cost_usd"]


def test_only_user_keys_are_used_and_never_echoed():
    code = (PARTS / "01_sharp_corners.py").read_text()
    body = {"code": code, "shop": client.get("/api/shop/default").json()}
    none = client.post("/api/fix_all", json=body)   # the server's own keys are never used
    assert none.status_code == 400 and "API keys" in none.json()["detail"]
    assert client.post("/api/convert", json={"name": "a.stl", "data": "c29saWQ="}).status_code == 400
    bad = client.post("/api/fix_all", json=body, headers={"X-LLM-Key": "not a key\n"})
    assert bad.status_code == 400 and "not a key" not in bad.text
    fake = "sk-test-" + "x" * 40   # a well-formed key OpenAI rejects: one cheap 401, no generation
    r = client.post("/api/review", json=body, headers={"X-LLM-Provider": "openai", "X-LLM-Key": fake})
    assert r.status_code == 502 and "rejected your API key" in r.json()["detail"] and "sk-test" not in r.text
    r = client.post("/api/convert", json={"name": "a.stl", "data": "c29saWQ="}, headers={"X-Cadena-Key": "cdn_" + "x" * 40})
    assert r.status_code == 400 and "cdn_xxxx" not in r.text


def test_two_labels_on_one_face_keep_that_face():
    """A hole's position and diameter labels share its match (the second used to re-attach to another face)."""
    from backend import geometry, topology
    mesh = topology.mesh_payload(geometry.run_cadquery((PARTS / "00_clean_plate.py").read_text()))
    hole = next(f for f in mesh["faces"] if f["fp"]["kind"] == "CYLINDER")
    labels = [{"id": p, "target": {"type": "face", "id": hole["id"], "fp": hole["fp"]}} for p in ("pos", "dia")]
    m = topology.match_targets(labels, mesh)
    assert m["pos"]["id"] == m["dia"]["id"] == hole["id"] and m["dia"]["status"] == "same"


def test_tool_cards_drive_the_verdict():
    """Round 3 (R3-5): what the shop's tools can't do is a HIGH card, not only a line in the quote."""
    slot = analyze((PARTS / "03_deep_narrow_pocket.py").read_text())
    assert slot["issues"][0]["check"] == "TOOL-01" and slot["issues"][0]["severity"] == "high"
    plate = analyze((PARTS.parent / "demo" / "motor_mount_rev_a.py").read_text())
    corners = next(i for i in plate["issues"] if i["check"] == "TOOL-04")
    assert corners["face_ids"] and "R1.5" in corners["limit"]["value"]
    assert not [i for i in analyze((PARTS.parent / "demo" / "motor_mount_rev_b.py").read_text())["issues"]]


def test_targets_of_one_feature_agree():
    """Round 3 (R3-8): the hole's ratio target took the stricter diameter limit of its sibling; a sharp corner gets one
    radius that clears every limit."""
    holes = analyze((PARTS / "04_small_deep_hole.py").read_text())["issues"]
    assert holes[0]["target"].endswith("hole diameter ≥ 3 mm")
    corner = next(i for i in analyze((PARTS / "01_sharp_corners.py").read_text())["issues"] if i["check"] == "F-01")
    assert corner["target"].startswith("corner radius ≥ 1.5 mm clears every corner-radius limit")


def test_whole_part_problems_hide_the_rest_and_the_price():
    rep = analyze(BOX.format("0.06, 0.04, 0.008"))
    assert [i["check"] for i in rep["issues"]] == ["PART-03"] and rep["summary"]["est_cost_usd"] is None


def test_datum_plane_is_not_moved_by_holes_moving_in_it():
    """Round 3: rev B's bottom datum showed 'moved 0.1 mm' because the bolt holes in it moved."""
    import json

    from backend import geometry, topology
    demo = PARTS.parent / "demo"
    labels = json.loads((demo / "motor_mount-settings.json").read_text())["intents"]
    mesh = topology.mesh_payload(geometry.run_cadquery((demo / "motor_mount_rev_b.py").read_text()))
    m = topology.match_targets(labels, mesh)
    datum = next(it for it in labels if "Datum" in it["why"])
    assert m[datum["id"]]["status"] == "reshaped"
    assert sum(1 for it in labels if m[it["id"]]["status"] == "moved") == 4   # the four frame bolts
