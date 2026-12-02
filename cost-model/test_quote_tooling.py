"""Shop-quote tooling (pricing.quote_tooling) on the usability test parts. Run from cost-model/ with the repo venv:

    ../.venv/bin/python -m pytest -q test_quote_tooling.py

The FabriCAD-convention price must not depend on any of it (validate.py checks that against FabriCAD's labels).
"""
import copy
from pathlib import Path

import pytest

from predict import predict
from pricing import load_shop

PARTS = Path(__file__).resolve().parents[1] / "usability"


def part(rel: str, **subs):
    src = (PARTS / rel).read_text()
    for a, b in subs.items():
        assert a in src, a
        src = src.replace(a, b)
    ns: dict = {}
    exec(src, ns)
    x = ns.get("part") or ns.get("result")
    return x.val() if hasattr(x, "val") else x


def shop_with(end_mills=None, drills=None) -> dict:
    s = copy.deepcopy(load_shop())
    if end_mills is not None:
        s["tools"]["end_mills"] = [{"diameter_mm": d, "reach_mm": r} for d, r in end_mills]
    if drills is not None:
        s["tools"]["drills_mm"] = drills
    return s


@pytest.fixture(scope="module")
def plate_a():
    return part("demo/motor_mount_rev_a.py")


def test_t_slot_is_roughed_through_its_neck_and_left_unpriced():
    r = predict(part("test-parts/08_undercut.py"), "aluminium", quantity=1)
    slot = next(t for t in r["quote"]["tooling"] if t["kind"] == "milling")
    assert slot["rough"] <= 8                          # the 8 mm neck, not the 20 mm groove (was Ø20)
    assert any("undercut" in n for n in r["not_priced"])


def test_tighter_corners_cost_more_in_the_quote_only(plate_a):
    sharp = predict(plate_a, "aluminium", quantity=10)
    round_ = predict(part("demo/motor_mount_rev_a.py", **{"POCKET_CORNER_R = 0.5": "POCKET_CORNER_R = 3.0"}), "aluminium", quantity=10)
    assert round_["total_cost"] == sharp["total_cost"]                  # FabriCAD convention: corners don't count
    assert round_["quote"]["times_min"]["machine_per_piece"] < sharp["quote"]["times_min"]["machine_per_piece"] - 1
    pocket = lambda r: next(t for t in r["quote"]["tooling"] if t["kind"] == "milling")  # noqa: E731
    assert pocket(sharp)["finish"] == 3 and pocket(round_)["finish"] == 6   # R0.5 needs the smallest tool; R3 a Ø6


def test_out_of_reach_is_not_priced():
    shop = shop_with(end_mills=[(3, 12), (6, 24), (10, 35)])
    r = predict(part("test-parts/03_deep_narrow_pocket.py"), "aluminium", shop=shop, quantity=1)
    assert any("reaches 45 mm" in n for n in r["quote"]["not_priced"])


def test_hole_without_its_drill_is_opened_out(plate_a):
    no_55 = predict(plate_a, "aluminium", shop=shop_with(drills=[2, 3.4, 4]), quantity=1)
    with_55 = predict(plate_a, "aluminium", shop=shop_with(drills=[2, 3.4, 4, 5.5]), quantity=1)
    bolt = lambda r: next(t for t in r["quote"]["tooling"] if t["kind"] == "hole" and t["drill"] in (4, 5.5) and abs(abs(t["at"][0]) - 46.8) < 0.2)  # noqa: E731
    assert bolt(no_55)["drill"] == 4 and bolt(no_55)["open_out"]            # Ø5.5 from a Ø4 drill, opened out
    assert bolt(with_55)["drill"] == 5.5 and bolt(with_55)["open_out"] is None
    assert with_55["quote"]["per_piece"] < no_55["quote"]["per_piece"]


def test_hole_no_tool_can_make_is_not_priced(plate_a):
    r = predict(plate_a, "aluminium", shop=shop_with(drills=[3.4, 4, 5.5]), quantity=1)   # no drill or end mill ≤ Ø2
    assert any("Ø2 hole" in n for n in r["quote"]["not_priced"])
