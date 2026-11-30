"""One evaluator per check.kind: below, at and above the threshold, plus approx, exception-style gates and compound."""

import copy

import pytest
from conftest import RULES, make_ctx, make_feature, make_inventory, make_part, run

from cnc_dfm.evaluate import evaluate_all
from cnc_dfm.evaluate.core import Target
from cnc_dfm.evaluate.kinds import EVALUATORS


def corner(r, **kw):
    return make_feature("internal_vertical_corner", corner_radius=r, **kw)


# threshold ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("r,status", [(0.3, "fail"), (0.381, "pass"), (0.5, "pass")])
def test_threshold_ge(r, status):
    assert run("F-02.1", corner(r))["status"] == status


@pytest.mark.parametrize("r,status", [(0.0, "fail"), (0.001, "pass")])
def test_threshold_gt_at_limit_fails(r, status):
    assert run("F-01", corner(r))["status"] == status


def test_threshold_margin_band_is_review():
    out = run("F-02.1", corner(0.36, unc=0.05))
    assert out["status"] == "review" and out["margin"] < 0 and "margin band" in out["reason"]


@pytest.mark.parametrize("angle,status", [(85, "fail"), (90, "pass"), (89.995, "pass"), (95, "fail")])
def test_threshold_equality_on_angle(angle, status):
    assert (
        run(
            "F-11",
            make_feature("floor_fillet", ["bottom_fillet"], wall_floor_angle=angle),
            rule=RULES["F-11"] | {"feature": "floor_fillet"},
        )["status"]
        == status
    )


@pytest.mark.parametrize("hrc,status", [(30, "pass"), (45, "review"), (47, "review"), (48, "fail")])
def test_threshold_approx_band(hrc, status):
    """M-01.2 is approx: band = 5 % of 45 HRC = 2.25 (D-18)."""
    ctx = make_ctx(material={"class": "metal", "detail": "4140", "tags": ["hardened"], "hardness_hrc": hrc})
    assert run("M-01.2", ctx=ctx)["status"] == status


def test_threshold_missing_input_is_not_evaluated():
    ctx = make_ctx(material={"class": "metal", "detail": "x", "tags": ["hardened"], "hardness_hrc": None})
    out = run("M-01.2", ctx=ctx)
    assert out["status"] == "not_evaluated" and out["missing_inputs"] == ["context.material.hardness_hrc"]


def test_material_data_not_applicable_when_known_not_hardened():
    assert run("M-01.2")["status"] == "not_applicable"


# ratio --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("depth,status", [(20, "pass"), (30, "pass"), (32, "fail")])
def test_ratio(depth, status):
    hole = make_feature("hole", hole_diameter=3.0, hole_depth=depth)
    assert run("H-03.1", hole)["status"] == status


def test_ratio_zero_denominator_fails_when_bounded_above():
    out = run("F-04", corner(0.0, pocket_depth=10))
    assert out["status"] == "fail" and "unbounded" in out["reason"]


@pytest.mark.parametrize("depth,status", [(11, "pass"), (12, "pass"), (13, "fail")])
def test_ratio_tool_from_shop_end_mills(depth, status):
    """F-07: largest shop end mill with radius <= 3.1 mm is 6 mm (D-12)."""
    pocket = make_feature("pocket", ["milled_feature"], feature_depth=depth, min_concave_radius_or_gap=3.1)
    pocket["selectors"].append("milled_feature")
    assert run("F-07", pocket)["status"] == status


def test_ratio_tool_upper_bound_without_shop_tools():
    ctx = make_ctx(tools=None)
    deep = make_feature("milled_feature", feature_depth=10, corner_radius=1.0)
    shallow = make_feature("milled_feature", feature_depth=3, corner_radius=1.0)
    assert run("F-07", deep, ctx=ctx)["status"] == "fail"  # 10 / (at most 2) >= 5 > 2
    out = run("F-07", shallow, ctx=ctx)
    assert out["status"] == "not_evaluated" and out["missing_inputs"]


def test_ratio_tool_from_input_wins():
    ctx = make_ctx()
    ctx.inputs = {"tool_diameter_mm": [{"locator": {"point_mm": [0, 0, 0]}, "value": 10}]}
    f = make_feature("milled_feature", feature_depth=19, corner_radius=3.1)
    assert run("F-07", f, ctx=ctx)["status"] == "pass"


def test_f03_uses_the_planned_tool_and_is_a_minimum():
    """F-03 (D-60): at least 1.3 × the radius of the tool the shop would plan (shop mills Ø3, Ø6, Ø10)."""
    assert run("F-03", corner(1.95))["status"] == "pass"      # Ø3: 1.95 / 1.5 = 1.3
    assert run("F-03", corner(1.5))["status"] == "fail"       # only Ø3 fits, with no clearance
    assert run("F-03", corner(10))["status"] == "pass"        # Ø10: 2.0, more clearance is fine (was == 1.3)
    assert run("F-03", corner(3.0))["measured"] == 2.0        # Ø3, not the nearest Ø6 (3 / 3 = 1.0)


def test_f03_c27_example():
    """C-27: R6.5 with Ø10 and Ø12 stocked plans Ø10 (1.3), not the nearer Ø12 (1.08)."""
    ctx = make_ctx()
    ctx.tools = {"end_mills": [{"diameter_mm": 10}, {"diameter_mm": 12}]}
    assert run("F-03", corner(6.5), ctx=ctx)["status"] == "pass"


def test_f03_skips_tools_that_do_not_reach():
    ctx = make_ctx()
    ctx.tools = {"end_mills": [{"diameter_mm": 6, "reach_mm": 8}, {"diameter_mm": 10, "reach_mm": 30}]}
    assert run("F-03", corner(6.5, pocket_depth=20), ctx=ctx)["measured"] == 1.3   # Ø6 can't reach; Ø10


def test_thread_rules_use_nominal_diameter():
    cf = {"id": "CF-01", "name": "t", "thread": {"spec": "M4x0.7", "depth_mm": 8}}
    hole = make_feature("hole", ["tapped_hole"], cf="CF-01", hole_diameter=3.3, hole_depth=12)
    out = run("T-01.1", hole, cf=cf)
    assert out["status"] == "pass" and out["measured"] == 2.0  # 8 / 4, not 8 / 3.3 (D-39)


# comparison ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("floor,status", [(0.5, "pass"), (1.0, "fail"), (1.5, "fail")])
def test_comparison(floor, status):
    f = make_feature("floor_fillet", floor_fillet_radius=floor, corner_radius=1.0)
    assert run("F-09", f)["status"] == status


@pytest.mark.parametrize("t,status", [(0.5, "fail"), (0.762, "fail"), (1.0, "pass")])
def test_comparison_rule_reference(t, status):
    """W-01.3's right side resolves to the metal W-01.1 minimum (D-08)."""
    out = run("W-01.3", make_feature("wall", wall_thickness=t))
    assert out["status"] == status and out["required"] == "> 0.762"


# maximize / minimize ------------------------------------------------------------------------------------


def test_advisory_never_passes_or_fails():
    assert run("F-05", corner(0.3))["status"] == "advisory"
    assert run("F-06", part=make_part(distinct_corner_radius_count=3))["status"] == "advisory"
    assert run("F-06")["status"] == "not_evaluated"


# absence / presence -------------------------------------------------------------------------------------


@pytest.mark.parametrize("present,status", [(False, "pass"), (True, "fail"), (None, "not_evaluated")])
def test_absence(present, status):
    part = make_part()
    part["items"]["partial_hole"] = present
    assert run("H-05.1", part=part)["status"] == status


def test_absence_from_recognized_selector():
    ff = make_feature("floor_fillet", point=(5, 5, 5), floor_fillet_radius=1)
    assert run("F-08", inventory=make_inventory([ff]))["status"] == "review"  # present, no declaration list
    ctx = make_ctx()
    ctx.inputs = {
        "functional_features": [
            {"item": "floor_fillet", "locator": {"point_mm": [5, 5, 5]}, "reason": "fatigue"}
        ]
    }
    assert run("F-08", ctx=ctx, inventory=make_inventory([ff]))["status"] == "pass"
    ctx.inputs = {"functional_features": []}
    assert run("F-08", ctx=ctx, inventory=make_inventory([ff]))["status"] == "fail"
    assert run("F-08", inventory=make_inventory([], recognized={"floor_fillet"}))["status"] == "pass"
    assert run("F-08", inventory=make_inventory([], recognized=set()))["status"] == "not_evaluated"


@pytest.mark.parametrize("present,status", [(True, "pass"), (False, "fail"), (None, "not_evaluated")])
def test_presence(present, status):
    rule = copy.deepcopy(RULES["A-07"])
    inv = make_inventory()
    inv["part"]["items"]["parallel_clamping_faces"] = present
    out = EVALUATORS["presence"](rule, rule["check"], Target(inv["part"], inventory=inv), make_ctx(), {})
    assert out["status"] == status
    assert (
        run("A-07", inventory=inv)["status"] == "review"
    )  # review-only: the agent judges, even when unknown


# standard_size ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("d,status", [(2.9, "fail"), (3.0, "pass"), (3.1, "fail")])
def test_standard_size_numeric(d, status):
    assert run("H-01", make_feature("drilled_hole", hole_diameter=d))["status"] == status


def test_standard_size_missing_catalog():
    out = run("H-01", make_feature("drilled_hole", hole_diameter=3.0), ctx=make_ctx(tools={}))
    assert out["status"] == "not_evaluated" and out["missing_inputs"] == ["shop_profile.tools.drills_mm"]


@pytest.mark.parametrize(
    "spec,status", [("M1.6x0.35", "fail"), ("M2x0.4", "pass"), ("M4x0.7", "pass"), ("M2.5x0.45", "fail")]
)
def test_standard_size_thread_with_minimum(spec, status):
    cf = {"id": "CF-01", "name": "t", "thread": {"spec": spec, "depth_mm": 4}}
    assert run("T-02.1", make_feature("tapped_hole", cf="CF-01"), cf=cf)["status"] == status


@pytest.mark.parametrize(
    "size,status", [((80, 50, 40), "pass"), ((40, 80, 50), "pass"), ((80, 50, 39), "fail")]
)
def test_standard_size_stock(size, status):
    assert run("S-03", part=make_part(size))["status"] == status


# enum_value ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "face,conf,status",
    [("planar", "exact", "pass"), ("cylindrical", "exact", "fail"), ("planar", "low", "review")],
)
def test_enum_value(face, conf, status):
    f = make_feature("hole_on_curved_face", confidence=conf, entry_face_type=face)
    assert run("H-07.2", f)["status"] == status


# accessibility ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "dirs,status", [(["+Z"], "pass"), (["+X"], "fail"), ([], "fail"), (["-Z", "+X"], "pass")]
)
def test_accessibility_3axis_setups(dirs, status):
    assert run("A-01", make_feature("machined_surface", access=dirs))["status"] == status


@pytest.mark.parametrize(
    "d,status",
    [([1, 0, 0], "pass"), ([0, 0, -1], "fail"), ([0.5, 0, -0.2], "pass"), ([0.5, 0, -0.5], "fail")],
)
def test_accessibility_multi_axis_tilt(d, status):
    ctx = make_ctx(
        machine={
            "name": None,
            "config": "5-axis",
            "setups": None,
            "envelope_mm": None,
            "kinematics": {"tilt_deg": [-35, 120]},
        }
    )
    assert run("A-11", make_feature("machined_feature", access=[d]), ctx=ctx)["status"] == status


def test_accessibility_needs_kinematics():
    ctx = make_ctx(
        machine={"name": None, "config": "5-axis", "setups": None, "envelope_mm": None, "kinematics": None}
    )
    out = run("A-11", make_feature("machined_feature", access=[[1, 0, 0]]), ctx=ctx)
    assert out["status"] == "not_evaluated" and out["missing_inputs"] == ["context.machine.kinematics"]


# collision / envelope -----------------------------------------------------------------------------------


def test_collision_by_design():
    ctx = make_ctx(
        machine={
            "name": None,
            "config": "5-axis",
            "setups": None,
            "envelope_mm": None,
            "kinematics": {"tilt_deg": [0, 90]},
        }
    )
    assert run("A-12", make_feature("machined_feature"), ctx=ctx)["status"] == "not_evaluated"


@pytest.mark.parametrize(
    "size,status",
    [
        ((2000, 1000, 500), "pass"),
        ((2032, 1219.2, 609.6), "pass"),
        ((2033, 1000, 500), "fail"),
        ((700, 2100, 10), "fail"),
    ],
)
def test_envelope(size, status):
    assert run("S-01", part=make_part(size))["status"] == status


# annotation ---------------------------------------------------------------------------------------------


def test_annotation():
    full = {
        "id": "CF-01",
        "name": "t",
        "thread": {"spec": "M4x0.7", "depth_mm": 8, "type": "tapped", "countersink": "none"},
    }
    assert run("T-07.1", cf=full)["status"] == "pass"
    no_csk = copy.deepcopy(full)
    del no_csk["thread"]["countersink"]
    out = run("T-07.1", cf=no_csk)
    assert out["status"] == "fail" and out["measured"] == ["countersinks"]
    insert = copy.deepcopy(full)
    insert["thread"]["type"] = "insert"
    assert run("T-07.1", cf=insert)["measured"] == [
        "insert_part_number",
        "insert_orientation",
        "insert_depth",
        "insert_install_face",
    ]


# default_tolerance / tolerance_table --------------------------------------------------------------------


@pytest.mark.parametrize("tol,status", [(0.1, "fail"), (0.127, "pass"), (0.2, "pass"), (None, "pass")])
def test_default_tolerance(tol, status):
    assert run("TOL-01.1", ctx=make_ctx(general_tolerance_mm=tol))["status"] == status


@pytest.mark.parametrize("tol,status", [(0.1, "fail"), (0.127, "pass"), (0.2, "pass"), (None, "pass")])
def test_tolerance_table_by_length(tol, status):
    out = run("TOL-02.1", ctx=make_ctx(general_form_tolerance_mm=tol), part=make_part((200, 50, 40)))
    assert out["status"] == status


def test_tolerance_table_long_part_row():
    out = run("TOL-02.1", ctx=make_ctx(general_form_tolerance_mm=0.3), part=make_part((400, 50, 40)))
    assert out["status"] == "pass" and out["required"] == ">= ±0.254"


@pytest.mark.parametrize("half,status", [(0.03, "fail"), (0.04, "pass"), (0.05, "pass")])
def test_tolerance_table_by_operation(half, status):
    tol = {
        "parameter": "cavity_width",
        "nominal": 10,
        "upper": half,
        "lower": -half,
        "operation": "slot_width",
    }
    cf = {"id": "CF-01", "name": "slot", "tolerances": [tol]}
    assert run("TOL-05", cf=cf, tolerance=tol)["status"] == status


def test_tolerance_table_fit_and_missing_operation():
    fit = {"parameter": "hole_diameter", "fit": "H7"}
    assert run("TOL-05", cf={"id": "CF-01", "name": "b"}, tolerance=fit)["status"] == "not_evaluated"
    bare = {"parameter": "cavity_width", "nominal": 10, "upper": 0.1, "lower": -0.1}
    out = run("TOL-05", cf={"id": "CF-01", "name": "b"}, tolerance=bare)
    assert out["status"] == "not_evaluated" and out["missing_inputs"]


def test_declared_functional_finish_passes():
    cf = {"id": "CF-01", "name": "seat", "surface_finish_ra_um": 0.8, "locator": {"point_mm": [0, 0, 0]}}
    assert run("TOL-06", cf=cf)["status"] == "fail"
    ctx = make_ctx()
    ctx.inputs = {"functional_features": [{"item": "roughness_ra", "locator": None, "reason": "seal face"}]}
    assert run("TOL-06", cf=cf, ctx=ctx)["status"] == "pass"


# compound / manual --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "font,size,status",
    [
        ("sans_serif", 24, "pass"),
        ("serif", 24, "fail"),
        ("sans_serif", 12, "fail"),
        ("sans_serif", None, "not_evaluated"),
    ],
)
def test_compound(font, size, status):
    rule = copy.deepcopy(RULES["TX-02"])
    f = make_feature("machined_text", font_family_class=font, **({"font_size": size} if size else {}))
    inv = make_inventory([f])
    out = EVALUATORS["compound"](rule, rule["check"], Target(inv["part"], f, inventory=inv), make_ctx(), {})
    assert out["status"] == status


def test_by_design_statement_is_never_evaluated():
    f = make_feature("machined_text", font_family_class="sans_serif", font_size=24)
    assert run("TX-02", f)["status"] == "not_evaluated"


def test_manual_is_review():
    assert run("W-03")["status"] == "review"


# gates --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tags,status", [(["mild_steel"], "pass"), (["aluminum"], "not_applicable"), (None, "not_evaluated")]
)
def test_material_detail_gate(tags, status):
    ctx = make_ctx(material={"class": "metal", "detail": "x", "tags": tags, "hardness_hrc": None})
    ctx.inputs = {"tool_diameter_mm": [{"locator": None, "value": 6}]}
    slot = make_feature("end_milled_slot", slot_depth=5, corner_radius=3)
    assert run("P-04", slot, ctx=ctx)["status"] == status


def test_thread_wear_gate():
    cf = {"id": "CF-01", "name": "t", "thread": {"spec": "M4x0.7", "depth_mm": 8, "type": "tapped"}}
    f = make_feature("thread", cf="CF-01")
    assert run("T-06", f, cf=cf)["missing_inputs"] == ["critical_features[].thread.wear_concern"]
    cf["thread"]["wear_concern"] = True
    assert run("T-06", f, cf=cf)["status"] == "fail"
    cf["thread"]["type"] = "insert"
    assert run("T-06", f, cf=cf)["status"] == "pass"


# rule selection -----------------------------------------------------------------------------------------


def test_unrecognized_selector_is_not_evaluated_and_absent_feature_not_applicable():
    rules = [RULES["F-01"], RULES["H-03.1"]]
    inv = make_inventory([], recognized={"internal_vertical_corner"})
    out = {r["rule_id"]: r for r in evaluate_all(rules, inv, make_ctx())}
    assert out["F-01"]["status"] == "not_applicable"
    assert out["H-03.1"]["status"] == "not_evaluated" and "no recognizer" in out["H-03.1"]["reason"]


def test_unbound_critical_feature_rules_not_evaluated():
    ctx = make_ctx(critical_features={"CF-01": {"id": "CF-01", "name": "bore", "type": "hole", "locked": []}})
    hole = make_feature("hole", hole_diameter=3, hole_depth=10)
    inv = make_inventory(
        [hole],
        bindings=[
            {
                "cf_id": "CF-01",
                "status": "ambiguous",
                "feature_id": None,
                "candidates": [],
                "reason": "two holes",
            }
        ],
    )
    out = evaluate_all([RULES["H-03.1"]], inv, ctx)
    assert [r["status"] for r in out] == ["not_evaluated", "pass"]
    assert "binding ambiguous" in out[0]["reason"]
