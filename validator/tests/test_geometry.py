"""Recognizers on small CadQuery fixtures with known parameters, including the false-positive traps in
docs/validator.md (Testing), plus loader, binding and determinism."""

import copy
import sys
from pathlib import Path

import cadquery as cq
import pytest

from cnc_dfm import contracts, recognizers, request
from cnc_dfm.geometry import loader
from cnc_dfm.geometry.probe import RECOGNIZED, inventory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "cadena-cadquery-conversion"))
from test_parts import _parts

PARTS = {name: build for name, build, _ in _parts(cq)}
W = cq.Workplane


def _req(cfs=(), setups=("+Z", "-Z"), config="3-axis"):
    return {"schema": "validation_request/1", "request_id": "t", "iteration": 1,
            "model": {"path": "t.py", "entrypoint": "build", "units": "mm"},
            "context": {"material": {"class": "metal"}, "machine": {"config": config, "setups": list(setups)}},
            "critical_features": list(cfs)}  # fmt: skip


def probe(shape, cfs=(), setups=("+Z", "-Z")):
    if isinstance(shape, W):
        shape = shape.val()
    req = _req(cfs, setups)
    inv = inventory(shape, "0" * 64, req, request.resolve(req))
    contracts.validate(contracts._round(inv), "feature_inventory")
    return inv


def of(inv, ftype):
    return [f for f in inv["features"] if f["type"] == ftype]


# holes ---------------------------------------------------------------------------------------------------


def test_through_holes():
    holes = of(probe(PARTS["plate_4_holes"]()), "hole")
    assert len(holes) == 4
    for h in holes:
        p = h["parameters"]
        assert (p["hole_diameter"], p["hole_depth"], p["hole_type"]) == (6.0, 6.0, "through")
        assert p["material_to_wall"] == pytest.approx(5.0) and p["entry_face_type"] == "planar"
        assert set(h["access_directions"]) == {"+Z", "-Z"}


def test_blind_flat_bottom_hole():
    (h,) = of(probe(PARTS["deep_narrow_hole"]()), "hole")
    p = h["parameters"]
    assert (p["hole_diameter"], p["hole_depth"], p["hole_type"], p["bottom_geometry"]) == (
        3.0,
        60.0,
        "blind",
        "flat",
    )
    assert "blind_drilled_hole" in h["selectors"] and h["access_directions"] == ["+Z"]


def test_blind_drill_point_hole():
    r, depth = 2.5, 10  # 118 deg point: the cone drops r / tan(59 deg) below the bore
    profile = W("XZ").polyline([(0, 21), (r, 21), (r, 20 - depth), (0, 20 - depth - r / 1.6643)]).close()
    part = (
        W("XY").box(30, 30, 20, centered=(True, True, False)).cut(profile.revolve(360, (0, 0, 0), (0, 1, 0)))
    )
    (h,) = of(probe(part), "hole")
    assert h["parameters"]["bottom_geometry"] == "conical_standard_drill_point"
    assert h["parameters"]["hole_depth"] == pytest.approx(depth)


def test_counterbore_is_one_hole_not_two():
    holes = of(probe(PARTS["counterbored_block"]()), "hole")
    assert len(holes) == 2
    assert {h["subtype"] for h in holes} == {"counterbored_through"}
    assert {h["parameters"]["hole_diameter"] for h in holes} == {8.0}
    assert {h["parameters"]["hole_depth"] for h in holes} == {
        14.0
    }  # drilled section, below the 6 mm counterbore


def test_hole_on_curved_face_and_chamfered_bore():
    (h,) = of(probe(PARTS["cross_hole_pin"](), setups=["+X", "-X", "+Y", "-Y", "+Z", "-Z"]), "hole")
    assert h["parameters"]["entry_face_type"] == "curved" and "hole_on_curved_face" in h["selectors"]
    (b,) = of(probe(PARTS["bushing"]()), "hole")  # chamfered bore entry is looked through to the flat face
    assert b["parameters"]["entry_face_type"] == "planar"


def test_partial_hole_fraction():
    part = W("XY").box(40, 20, 10).faces(">Z").workplane().center(20 - 1.5, 0).hole(6)
    (p,) = of(probe(part), "partial_hole")
    assert 0.5 < p["parameters"]["hole_area_inside_material"] < 1.0
    assert probe(part)["part"]["items"]["hole_cavity_intersection"] is False


# pockets, corners, floor fillets --------------------------------------------------------------------------


def test_pocket_and_radiused_corners():
    inv = probe(PARTS["rounded_pocket_plate"]())
    (p,) = of(inv, "pocket")
    assert (p["parameters"]["pocket_depth"], p["parameters"]["cavity_width"]) == (8.0, 30.0)
    corners = of(inv, "internal_vertical_corner")
    assert len(corners) == 4 and {c["parameters"]["corner_radius"] for c in corners} == {5.0}
    assert {c["parameters"]["pocket_depth"] for c in corners} == {8.0}


def test_sharp_corners_are_radius_zero():
    corners = of(probe(PARTS["sharp_pocket_plate"]()), "internal_vertical_corner")
    assert len(corners) == 4 and {c["parameters"]["corner_radius"] for c in corners} == {0.0}


def test_external_fillet_is_not_an_internal_corner():
    inv = probe(W("XY").box(40, 30, 10).edges("|Z").fillet(3))
    assert of(inv, "internal_vertical_corner") == []
    assert {f["parameters"]["edge_break_type"] for f in of(inv, "outside_edge")} == {"fillet"}


def test_l_bracket_inner_edge_is_a_floor_edge_not_a_corner():
    inv = probe(PARTS["l_bracket"]())
    assert of(inv, "internal_vertical_corner") == []


def test_floor_fillet():
    part = (
        W("XY")
        .box(60, 40, 15)
        .faces(">Z")
        .workplane()
        .rect(40, 20)
        .cutBlind(-8)
        .faces("<Z[1]")
        .edges()
        .fillet(1)
    )
    inv = probe(part)
    fillets = of(inv, "floor_fillet")
    assert fillets and {f["parameters"]["floor_fillet_radius"] for f in fillets} == {1.0}
    assert {
        f["parameters"].get("wall_floor_angle") for f in fillets if "wall_floor_angle" in f["parameters"]
    } <= {90.0}


def test_slot_end_geometry():
    part = W("XY").box(60, 30, 10).faces(">Z").workplane().slot2D(30, 8).cutBlind(-4)
    inv = probe(part)
    slots = of(inv, "end_milled_slot") + of(inv, "pocket")
    assert slots and slots[0]["parameters"]["cavity_width"] == 8.0
    channel = of(probe(PARTS["u_channel"]()), "end_milled_slot")[0]
    assert "end_geometry" not in channel["parameters"]  # open at both ends: no ends to judge


# walls -------------------------------------------------------------------------------------------------


def test_shell_walls():
    walls = of(probe(PARTS["thin_shell_box"]()), "wall")
    assert walls and min(w["parameters"]["wall_thickness"] for w in walls) == pytest.approx(0.8)


def test_ribs_are_unsupported_low_confidence():
    inv = probe(PARTS["ribbed_plate"]())
    ribs = [w for w in of(inv, "unsupported_wall") if w["parameters"]["wall_thickness"] == pytest.approx(1.0)]
    assert len(ribs) == 3 and {r["confidence"] for r in ribs} == {"low"}
    assert {r["parameters"]["wall_height"] for r in ribs} == {15.0}


def test_thin_wall_between_two_pockets_no_single_cut_makes_it():
    part = W("XY").box(60, 30, 10).faces(">Z").workplane()
    part = part.pushPoints([(-10.3, 0), (10.3, 0)]).rect(20, 20).cutBlind(-6)
    walls = [w for w in of(probe(part), "wall") if w["parameters"]["wall_thickness"] == pytest.approx(0.6)]
    assert walls and walls[0]["parameters"]["wall_height"] == pytest.approx(6.0)


# outside edges, draft ------------------------------------------------------------------------------------


def test_chamfer_is_not_draft():
    inv = probe(PARTS["chamfered_block"]())
    assert {f["parameters"]["edge_break_type"] for f in of(inv, "outside_edge")} == {"chamfer_45"}
    assert inv["part"]["items"]["non_functional_draft_or_taper"] is False


def test_draft_is_not_chamfer():
    inv = probe(W("XY").rect(40, 30).extrude(20, taper=5))
    assert inv["part"]["items"]["non_functional_draft_or_taper"] is True
    assert of(inv, "outside_edge") == []


def test_plate_sides_are_not_chamfers():
    assert of(probe(PARTS["plate_4_holes"]()), "outside_edge") == []


# access ------------------------------------------------------------------------------------------------


def test_side_hole_on_3axis_is_low_confidence_access():
    inv = probe(PARTS["cross_hole_pin"]())
    (h,) = of(inv, "hole")
    hole_surfaces = [f for f in of(inv, "machined_surface") if set(f["faces"]) & set(h["faces"])]
    assert hole_surfaces and all(f["confidence"] == "low" for f in hole_surfaces)
    assert set(h["access_directions"]) == {"+X", "-X"}


def test_setup_count():
    assert (
        probe(PARTS["sharp_pocket_plate"]())["part"]["parameters"]["setup_count"] == 2
    )  # top pocket, bottom face


# binding -----------------------------------------------------------------------------------------------


def _cf(point, ctype="hole", direction=None, selector=None):
    return {
        "id": "CF-01",
        "name": "bore",
        "type": ctype,
        "function": "f",
        "locked": [],
        "locator": {"point_mm": point, "direction": direction, "selector": selector},
    }


def test_binding_bound_ambiguous_not_found():
    two = W("XY").box(40, 20, 6).faces(">Z").workplane().pushPoints([(0, 0), (6.8, 0)]).hole(6)
    (b,) = probe(two, [_cf([0, 0, 3])])["bindings"]
    assert b["status"] == "bound"
    (b,) = probe(two, [_cf([3.4, 0, 3])])["bindings"]
    assert b["status"] == "ambiguous" and len(b["candidates"]) == 2
    (b,) = probe(two, [_cf([15, 5, 3])])["bindings"]
    assert b["status"] == "not_found" and b["reason"]
    (b,) = probe(two, [_cf([3.4, 0, 3], direction=[1, 0, 0])])["bindings"]
    assert b["status"] == "not_found"  # direction rules both out


def test_selector_breaks_ties_only():
    two = W("XY").box(40, 20, 6).faces(">Z").workplane().pushPoints([(0, 0), (6.8, 0)]).hole(6)
    (b,) = probe(two, [_cf([3.4, 0, 3], selector=">X")])["bindings"]
    assert b["status"] == "bound"


def test_thread_selectors_come_from_the_critical_feature():
    cf = _cf([0, 0, 20], ctype="tapped_hole") | {"thread": {"spec": "M3x0.5", "depth_mm": 6}}
    inv = probe(
        PARTS["deep_narrow_hole"]().translate((0, 0, 0)), [cf | {"locator": {"point_mm": [0, 0, 35]}}]
    )
    (h,) = of(inv, "hole")
    assert inv["bindings"][0]["status"] == "bound"
    assert {"tapped_hole", "blind_tapped_hole", "thread"} <= set(h["selectors"])


# probe as a whole ----------------------------------------------------------------------------------------


def test_probe_is_deterministic_and_matches_the_registry():
    a = contracts.dumps(probe(PARTS["motor_mount"]()))
    b = contracts.dumps(probe(PARTS["motor_mount"]()))
    assert a == b
    produced = recognizers.produced("parameters")
    for name in (
        "motor_mount",
        "rounded_pocket_plate",
        "ribbed_plate",
        "counterbored_block",
        "chamfered_block",
    ):
        inv = probe(PARTS[name]())
        for f in inv["features"]:
            assert set(f["selectors"]) <= set(RECOGNIZED), f["selectors"]
            assert set(f["parameters"]) <= produced, f["parameters"]
        assert set(inv["part"]["parameters"]) <= produced
        assert set(inv["part"]["items"]) <= recognizers.produced("items")


def test_unrecognized_regions_are_reported():
    inv = probe(PARTS["slotted_plate"]())  # through slots: no floor, walls unclaimed
    assert inv["unrecognized"] and all(r["reason"] for r in inv["unrecognized"])


# loader ------------------------------------------------------------------------------------------------


def _model(tmp_path, body):
    p = tmp_path / "m.py"
    p.write_text(body)
    return str(p)


def test_loader_runs_entrypoint_with_parameters(tmp_path):
    path = _model(
        tmp_path, "import cadquery as cq\ndef build(w=10):\n    return cq.Workplane().box(w, 5, 5)\n"
    )
    shape, digest, _ = loader.load({"path": path, "entrypoint": "build", "parameters": {"w": 20}})
    assert shape.BoundingBox().xlen == pytest.approx(20) and len(digest) == 64


def test_loader_reads_module_variable_and_rejects_parameters(tmp_path):
    path = _model(tmp_path, "import cadquery as cq\nresult = cq.Workplane().box(1, 2, 3)\n")
    assert loader.load({"path": path, "entrypoint": "result"})[0].BoundingBox().zlen == pytest.approx(3)
    with pytest.raises(loader.ModelError, match="not callable"):
        loader.load({"path": path, "entrypoint": "result", "parameters": {"w": 1}})


def test_loader_timeout_and_errors(tmp_path):
    slow = _model(tmp_path, "import time\ntime.sleep(30)\nresult = None\n")
    with pytest.raises(loader.ModelError, match="did not finish"):
        loader.load({"path": slow, "entrypoint": "result"}, timeout_s=2)
    bad = _model(tmp_path, "raise ValueError('boom')\n")
    with pytest.raises(loader.ModelError, match="boom"):
        loader.load({"path": bad, "entrypoint": "result"})


def test_converted_program_and_step_input():
    conv = ROOT.parent / "cadena-cadquery-conversion/examples/04_flange"
    shape, _, _ = loader.load({"path": str(conv / "cadquery_mm.py"), "entrypoint": "result"})
    inv = probe(shape)
    bolt = [h for h in of(inv, "hole") if h["parameters"]["hole_diameter"] == 7.0]
    assert len(bolt) == 4  # CADENA found 4 of the 6 bolt holes: a reconstruction error, not a DFM finding
    step, _, _ = loader.load({"path": str(conv / "original.step")})
    assert len([h for h in of(probe(step), "hole") if h["parameters"]["hole_diameter"] == 7.0]) == 6


def test_example_request_end_to_end(tmp_path):
    req, ctx = request.load(ROOT / "fixtures/examples/validation_request.iter1.yaml")
    from cnc_dfm.geometry.probe import probe as run_probe

    inv = run_probe(copy.deepcopy(req), ctx)
    assert [b["status"] for b in inv["bindings"]] == ["bound", "bound"]
    corner = of(inv, "internal_vertical_corner")[0]["parameters"]
    assert corner == {"corner_radius": 0.3, "pocket_depth": 10.0}
