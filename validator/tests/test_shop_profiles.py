"""Every profile in shops/ matches the shared schema and carries what the cost model needs."""

import sys
from pathlib import Path

import pytest

from cnc_dfm import contracts

REPO = Path(__file__).resolve().parents[2]
SHOPS = sorted((REPO / "shops").glob("*.yaml"))
sys.path.insert(0, str(REPO / "cost-model"))


@pytest.mark.parametrize("path", SHOPS, ids=lambda p: p.name)
def test_shop_profile_validates(path):
    contracts.load_validated(path, "shop_profile")


@pytest.mark.parametrize("path", SHOPS, ids=lambda p: p.name)
def test_costing_materials_exist(path):
    import pricing

    shop = pricing.load_shop(path)
    names = {m["name"] for m in shop.get("materials", [])}
    for row in shop["costing"]["removal_rates_mm3_min"]:
        assert row["material"] in names, f"removal rates for {row['material']!r}, which is not in materials"
    for proc in ("milling", "drilling"):
        assert pricing.tools(shop, proc)


def test_default_profile_exists():
    import pricing

    assert pricing.DEFAULT_SHOP in SHOPS
