"""LLM usage and cost per generation: pricing, the usage block, the CSV log and the API's usage field.

Scripted agents only: no OpenAI or Anthropic API is ever called here.
"""
import csv
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import checks, llm_usage
from backend.llm_pricing import cost_usd
from backend.samples import SAMPLES
from backend.shop import new_shop

CODE = SAMPLES["sensor_bracket"]["code"]


def test_gpt5_price():
    # 1M input of which 400k cached, 100k output: 0.6 * 1.25 + 0.4 * 0.125 + 0.1 * 10
    assert cost_usd("gpt-5", 1_000_000, 400_000, 100_000) == (pytest.approx(1.8), None)
    assert cost_usd("gpt-5", 0, 0, 0) == (0.0, None)


def test_unknown_model_has_no_price():
    assert cost_usd("claude-opus-5-5", 1000, 0, 1000) == (None, "price not in table")
    assert cost_usd(None, 1000, 0, 1000) == (None, "price not in table")


def test_openai_block_counts_cached_and_reasoning_once():
    raw = {"provider": "openai", "model": "gpt-5", "calls": 6, "input_tokens": 12_300, "cached_tokens": 8_000,
           "output_tokens": 4_500, "reasoning_tokens": 3_000}
    u = llm_usage.block(raw)
    assert u == {"provider": "openai", "model": "gpt-5", "calls": 6, "input_tokens": 12_300,
                 "cached_input_tokens": 8_000, "output_tokens": 4_500, "reasoning_tokens": 3_000,
                 "cost_usd": pytest.approx((4_300 * 1.25 + 8_000 * 0.125 + 4_500 * 10) / 1e6), "price_note": None}


def test_claude_block_adds_cache_reads_and_writes_to_input():
    raw = {"provider": "claude", "model": "claude-opus-5-5", "calls": 2, "input_tokens": 10,
           "cache_read_input_tokens": 900, "cache_creation_input_tokens": 90, "output_tokens": 40}
    u = llm_usage.block(raw)
    assert (u["input_tokens"], u["cached_input_tokens"], u["output_tokens"]) == (1000, 900, 40)
    assert u["reasoning_tokens"] is None and u["cost_usd"] is None and u["price_note"] == "price not in table"


def test_no_calls_no_block():
    assert llm_usage.block({}) is None
    assert llm_usage.block({"provider": "openai", "model": "gpt-5", "calls": 0}) is None


def test_csv_header_once_and_rows(tmp_path):
    path = tmp_path / "runs" / "llm_usage.csv"   # folder created on first write
    u = llm_usage.block({"provider": "openai", "model": "gpt-5", "calls": 1, "input_tokens": 10, "output_tokens": 2})
    llm_usage.log("fix", "Sensor bracket", "gui-abc", ["ISS-001"], u, "ok", path)
    llm_usage.log("fix_all", "Sensor bracket", "gui-abc", ["ISS-001", "ISS-002"], u, "error", path)
    rows = list(csv.DictReader(path.open()))
    assert path.read_text().count("timestamp") == 1 and len(rows) == 2
    assert rows[1]["endpoint"] == "fix_all" and rows[1]["issue_ids"] == "ISS-001;ISS-002" and rows[1]["outcome"] == "error"
    assert rows[0]["reasoning_tokens"] == "0" and rows[0]["price_note"] == "" and float(rows[0]["cost_usd"]) > 0
    assert list(rows[0]) == llm_usage.COLUMNS


# ---------------------------------------------------------------- API (scripted agents)
@pytest.fixture
def api(monkeypatch, tmp_path):
    import api as api_module

    monkeypatch.setattr(llm_usage, "CSV", tmp_path / "llm_usage.csv")
    monkeypatch.setattr(checks, "_REVIEWED", type(checks._REVIEWED)())   # no review carried over between tests
    scripted_review(monkeypatch, calls=0)   # a fix needs a review first; by default it makes no API call
    # The user's key, as the UI sends it (backend/keys.py); the scripted agents never use it.
    client = TestClient(api_module.app, headers={"X-LLM-Provider": "openai", "X-LLM-Key": "sk-test-" + "x" * 40})
    return client, tmp_path / "llm_usage.csv"


def scripted_review(monkeypatch, calls=2, fail=False, seen=None):
    """The validator agent's review: `calls` API calls, no review document (the report stays as checked)."""
    import cnc_dfm_review
    from cnc_dfm_review import ReviewError
    from cnc_dfm_review.agent import add_usage

    def fake_review(req, ctx, inv, results, provider="openai", usage=None, **_):
        if seen is not None:
            seen.append(req["request_id"])
        for _ in range(calls):
            add_usage(usage, input_tokens=1000, output_tokens=200, cached_tokens=500, reasoning_tokens=100)
        if fail:
            raise ReviewError("no accepted review within 30 turns")
        return None

    monkeypatch.setattr(cnc_dfm_review, "review", fake_review)


def scripted_designer(monkeypatch, fail=False, briefs=None):
    """A proposer that 'made' 3 API calls, then fixes the corners (or fails)."""
    from dfm_designer import proposer
    from dfm_designer.agent import ProposerError
    from dfm_designer.proposal import CodeEdit, Proposal

    class Scripted:
        def __init__(self, **_):
            self.model, self.calls = "gpt-5", 3
            self.usage = {"input_tokens": 9000, "cached_tokens": 6000, "output_tokens": 1500, "reasoning_tokens": 900}

        def propose(self, req, work, params, source):
            if briefs is not None:
                briefs.append([i["issue_id"] for i in work.issues])
            if fail:
                raise ProposerError("model stopped without calling submit_proposal")
            ids = [i["issue_id"] for i in work.issues]
            return Proposal(req["request_id"], 1, code_edit=CodeEdit(source.replace("CORNER_R = 0.5", "CORNER_R = 2.0"),
                                                                    ids, "corners to an R2 tool radius"))

    monkeypatch.setitem(proposer.PROPOSERS, "openai", Scripted)


BODY = {"code": CODE, "shop": new_shop(), "material": "Aluminum 6061", "intents": [], "verdicts": {},
        "part": "Sensor bracket"}
EXPECTED = {"provider": "openai", "model": "gpt-5", "calls": 3, "input_tokens": 9000, "cached_input_tokens": 6000,
            "output_tokens": 1500, "reasoning_tokens": 900,
            "cost_usd": pytest.approx((3000 * 1.25 + 6000 * 0.125 + 1500 * 10) / 1e6), "price_note": None}


def test_fix_all_returns_usage_and_logs_a_row(api, monkeypatch):
    client, path = api
    scripted_designer(monkeypatch)
    client.post("/api/review", json=BODY)   # review, then fix
    r = client.post("/api/fix_all", json={**BODY, "brief": {}})
    assert r.status_code == 200, r.text
    out = r.json()
    assert "CORNER_R = 2.0" in out["code"] and out["proposal"] and out["applied"]   # existing fields unchanged
    assert out["usage"] == EXPECTED
    (row,) = csv.DictReader(path.open())
    assert row["endpoint"] == "fix_all" and row["part"] == "Sensor bracket" and row["outcome"] == "ok"
    assert row["request_id"].startswith("gui-") and row["issue_ids"].startswith("ISS-") and row["calls"] == "3"


def test_fix_one_card(api, monkeypatch):
    client, path = api
    scripted_designer(monkeypatch)
    client.post("/api/review", json=BODY)
    card = next(i for i in client.post("/api/analyze", json=BODY).json()["report"]["issues"] if i["rule_issue_ids"])
    r = client.post("/api/fix", json={**BODY, "brief": {}, "issue_id": card["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["usage"] == EXPECTED
    (row,) = csv.DictReader(path.open())
    assert row["endpoint"] == "fix" and row["issue_ids"] == card["id"]


def test_failed_fix_is_still_logged(api, monkeypatch):
    client, path = api
    scripted_designer(monkeypatch, fail=True)
    client.post("/api/review", json=BODY)
    r = client.post("/api/fix_all", json={**BODY, "brief": {}})
    assert r.status_code == 502 and "submit_proposal" in r.json()["detail"]
    (row,) = csv.DictReader(path.open())
    assert row["outcome"] == "error" and row["calls"] == "3"


def test_review_returns_usage(api, monkeypatch):
    import cnc_dfm_review
    from cnc_dfm_review.agent import add_usage

    def fake_review(req, ctx, inv, results, provider="openai", usage=None, **_):
        assert provider == "openai"
        for _ in range(2):
            add_usage(usage, input_tokens=1000, output_tokens=200, cached_tokens=500, reasoning_tokens=100)
        return None   # no review doc: the report is built as without review

    monkeypatch.setattr(cnc_dfm_review, "review", fake_review)
    client, path = api
    r = client.post("/api/review", json=BODY)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["report"]["issues"]
    assert out["usage"] == {"provider": "openai", "model": "gpt-5", "calls": 2, "input_tokens": 2000,
                            "cached_input_tokens": 1000, "output_tokens": 400, "reasoning_tokens": 200,
                            "cost_usd": pytest.approx((1000 * 1.25 + 1000 * 0.125 + 400 * 10) / 1e6),
                            "price_note": None}
    (row,) = csv.DictReader(path.open())
    assert row["endpoint"] == "review" and row["issue_ids"] == ""


def test_fix_needs_a_review_first(api, monkeypatch):
    """The pipeline is review, then fix: no fix on a version the validator agent hasn't reviewed."""
    client, _ = api
    scripted_designer(monkeypatch)
    for path in ("/api/fix_all", "/api/fix"):
        r = client.post(path, json={**BODY, "brief": {}, "issue_id": "ISS-001"})
        assert r.status_code == 409 and "validator agent first" in r.json()["detail"]
    client.post("/api/review", json=BODY)
    rep = client.post("/api/analyze", json=BODY).json()["report"]
    assert rep["reviewed"] and rep["reviewed_at"]   # later checks of this version show the review
    assert client.post("/api/fix_all", json={**BODY, "brief": {}}).status_code == 200
    edited = {**BODY, "code": BODY["code"] + "\n# edited\n"}   # another version: not reviewed
    assert client.post("/api/fix_all", json={**edited, "brief": {}}).status_code == 409


def test_designer_gets_the_reviewed_brief(api, monkeypatch):
    """Findings the review dismissed don't reach the designer: here the review's brief has only the first issue."""
    client, _ = api
    scripted_designer(monkeypatch, briefs=(briefs := []))
    client.post("/api/review", json=BODY)
    entry = next(iter(checks._REVIEWED.values()))
    keep = entry["brief"]["issues"][0]["issue_id"]
    entry["brief"] = {**entry["brief"], "issues": entry["brief"]["issues"][:1]}
    client.post("/api/fix_all", json={**BODY, "brief": {}})
    assert briefs == [[keep]]


def test_guard_rejects_a_fix_that_makes_the_part_unmakeable(api, monkeypatch):
    """Round 3: the agent tapered the 45 mm slot the wrong way (a dovetail) and the app called it a fix. A change that
    adds a can't-make finding (undercut, out of reach, ...) is not applied."""
    from dfm_designer import proposer
    from dfm_designer.proposal import CodeEdit, Proposal

    slot = (Path(__file__).resolve().parents[2] / "usability" / "test-parts" / "03_deep_narrow_pocket.py").read_text()

    class Dovetail:
        def __init__(self, **_):
            self.model, self.calls, self.usage = "gpt-5", 1, {"input_tokens": 10, "output_tokens": 10}

        def propose(self, req, work, params, source):
            # Dale's run: the taper narrows upward, so the slot opens 3.3 mm wide over a wider bottom
            bad = source.replace('extrude(45).edges("|Z").fillet(2)', 'extrude(45, taper=3).faces("<Z").edges().fillet(2)')
            return Proposal(req["request_id"], 1, code_edit=CodeEdit(bad,
                                                                    [i["issue_id"] for i in work.issues], "taper the slot"))

    monkeypatch.setitem(proposer.PROPOSERS, "openai", Dovetail)
    client, _ = api
    body = {**BODY, "code": slot}
    client.post("/api/review", json=body)
    r = client.post("/api/fix_all", json={**body, "brief": {}})
    assert r.status_code == 502 and "not applied" in r.json()["detail"], r.text
