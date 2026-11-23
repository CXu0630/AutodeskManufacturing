"""Hand-written inventories and contexts for engine tests. No CadQuery."""

import copy
import hashlib

import pytest

from cnc_dfm import ruleset
from cnc_dfm.evaluate import evaluate_rule
from cnc_dfm.evaluate.core import Target
from cnc_dfm.request import Context

ALL_RULES = ruleset.load()["rules"]
RULES = {r["id"]: r for r in ALL_RULES}
TOOLS = {
    "end_mills": [{"diameter_mm": 3}, {"diameter_mm": 6}, {"diameter_mm": 10, "corner_radius_mm": 0.5}],
    "bullnose_corner_radii_mm": [0.5, 1.0],
    "drills_mm": [2.5, 3.0, 3.3, 4.2, 5.0],
    "keyseat_cutters": [{"diameter_mm": 12, "width_mm": 3}],
}


def make_ctx(**kw) -> Context:
    base = {
        "material": {"class": "metal", "detail": "6061-T6", "tags": ["aluminum"], "hardness_hrc": None},
        "machine": {
            "name": None,
            "config": "3-axis",
            "setups": ["+Z", "-Z"],
            "envelope_mm": None,
            "kinematics": None,
        },
        "tools": copy.deepcopy(TOOLS),
        "thread_series": ["M2x0.4", "M3x0.5", "M4x0.7"],
        "stock_sizes_mm": [[80, 50, 40]],
        "blank_type": "stock",
    }
    base.update(kw)
    return Context(**base)


def make_part(size=(80, 50, 40), **params):
    return {
        "bbox_mm": {"min": [0, 0, 0], "max": list(size), "size": list(size)},
        "volume_mm3": 1.0,
        "solid_count": 1,
        "face_count": 6,
        "face_types": {"plane": 6},
        "stock_estimate_mm": list(size),
        "derived_setups": ["+Z"],
        "uncertainty_mm": 0.0,
        "parameters": {"bounding_box": list(size), "overall_dimensions": list(size), **params},
        "items": {},
    }


def make_feature(
    ftype,
    selectors=None,
    *,
    fid=None,
    unc=0.0,
    confidence="exact",
    cf=None,
    point=(0, 0, 0),
    access=("+Z",),
    adjacent=(),
    **params,
):
    return {
        "feature_id": fid
        or f"{ftype}-{hashlib.sha256(repr((ftype, point, params)).encode()).hexdigest()[:8]}",
        "type": ftype,
        "subtype": None,
        "selectors": sorted(set(selectors or []) | {ftype}),
        "recognizer": "test",
        "location": {"point_mm": list(point), "axis": [0, 0, 1]},
        "parameters": params,
        "access_directions": list(access),
        "adjacent_feature_ids": list(adjacent),
        "confidence": confidence,
        "uncertainty_mm": unc,
        "critical_feature_id": cf,
        "faces": [0],
    }


def make_inventory(features=(), part=None, recognized=None, bindings=(), unrecognized=()):
    features = list(features)
    sel = set(recognized if recognized is not None else {s for f in features for s in f["selectors"]})
    return {
        "schema": "feature_inventory/1",
        "request_id": "t",
        "iteration": 1,
        "model": {"path": "m.py", "sha256": "0" * 64},
        "part": part or make_part(),
        "features": features,
        "bindings": list(bindings),
        "unrecognized": list(unrecognized),
        "recognized_selectors": sorted(sel),
    }


def run(rule_id, feature=None, ctx=None, part=None, cf=None, tolerance=None, inventory=None, rule=None):
    ctx = ctx or make_ctx()
    rule = rule or copy.deepcopy(RULES[rule_id])
    inventory = inventory or make_inventory([feature] if feature else [], part)
    target = Target(inventory["part"], feature, cf, tolerance, inventory)
    rules = ruleset.applicable(ALL_RULES, ctx.material["class"], ctx.machine["config"])
    return evaluate_rule(rule, target, ctx, {"rules": rules})


@pytest.fixture
def ctx():
    return make_ctx()
