"""Golden runs (fixtures/golden): every case reproduces its expected results.json / brief.json / diff.json byte for
byte. Regenerate deliberately with `python tools/golden.py --update` and review the diff."""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import golden

REQUIRED = {"clean_part", "mixed", "conflict", "binding_failure", "missing_input", "machine_3axis", "machine_5axis",
            "regression_new_issue", "locked_changed"}  # fmt: skip


def test_required_cases_exist():
    assert {c.name for c in golden.cases()} == REQUIRED


@pytest.mark.parametrize("case", golden.cases(), ids=lambda c: c.name)
def test_golden_case(case, monkeypatch):
    monkeypatch.chdir(ROOT)
    assert golden.compare(case, golden.run_case(case)) == []
    assert os.path.exists(case / "expected" / "iter-1" / "brief.json")
