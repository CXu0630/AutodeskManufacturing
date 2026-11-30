"""Review agent loop with a scripted client: the tools (real cross-checks) run, the model's turns are canned."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from cnc_dfm import contracts, request
from cnc_dfm.evaluate import evaluate_request
from cnc_dfm.geometry.probe import probe
from cnc_dfm_review import ReviewError, review

ROOT = Path(__file__).resolve().parents[1]


def call(name, args, i):
    return NS(type="tool_use", id=f"toolu_{i}", name=name, input=args)


def message(*blocks, stop="tool_use"):
    return NS(content=list(blocks), stop_reason=stop, stop_details=None)


class FakeClient:
    def __init__(self, script):
        self.script, self.requests = list(script), []
        self.beta = NS(messages=NS(stream=self._stream))

    def _stream(self, **kw):
        self.requests.append(kw)
        msg = self.script.pop(0)

        class Ctx:
            def __enter__(self):
                return NS(get_final_message=lambda: msg)

            def __exit__(self, *a):
                return False

        return Ctx()


@pytest.fixture(scope="module")
def run():
    import os

    cwd = os.getcwd()
    os.chdir(ROOT)
    req, ctx = request.load("fixtures/golden/mixed/request.yaml")
    inv = probe(req, ctx)
    yield req, ctx, inv, evaluate_request(req, ctx, inv)
    os.chdir(cwd)


def test_review_needs_two_methods_then_validates(run, monkeypatch):
    monkeypatch.chdir(ROOT)
    req, ctx, inv, results = run
    wall = next(f["feature_id"] for f in inv["features"] if f["type"] == "wall")
    pending = next(r for r in results["results"] if r["status"] == "review")
    decision = {"rule_id": pending["rule_id"], "feature_id": pending["feature_id"], "decision": "needs_user",
                "rationale": "inside the margin band", "user_question": "Can the shop hold this?",
                "evidence": [{"kind": "cross_check", "detail": "ray cast"}]}
    submit = {"decisions": [decision], "overrides": []}
    client = FakeClient([
        message(call("submit_review", submit, 1)),                                      # too early: rejected
        message(call("cross_check", {"method": "bbox"}, 2),
                call("cross_check", {"method": "thickness", "feature_id": wall, "quantity": "wall_thickness"}, 3)),
        message(call("submit_review", submit, 4)),
    ])
    doc = review(req, ctx, inv, results, client=client)
    assert contracts.validate(doc, "review", "review")
    assert {c["method"] for c in doc["cross_checks"]} == {"bounding_box", "ocp_distance"}
    first_result = client.requests[1]["messages"][2]["content"][0]   # briefing, submit, its rejection
    assert first_result["is_error"] and "2 different methods" in first_result["content"]
    assert "Cross-checks first" in json.dumps(client.requests[0]["system"])   # the skill is the system prompt


def test_no_submission_is_an_error(run, monkeypatch):
    monkeypatch.chdir(ROOT)
    req, ctx, inv, results = run
    idle = [message(NS(type="text", text="done"), stop="end_turn")] * 3
    with pytest.raises(ReviewError, match="without calling submit_review"):
        review(req, ctx, inv, results, client=FakeClient(idle))
