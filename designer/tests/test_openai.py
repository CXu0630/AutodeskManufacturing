"""OpenAIProposer loop driven by a scripted fake Responses client: tools run for real, the model's turns are canned."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from cnc_dfm import contracts

from dfm_designer.agent import ProposerError
from dfm_designer.brief import load_brief, work_list
from dfm_designer.model import current_parameters
from dfm_designer.openai_proposer import OpenAIProposer

VALIDATOR = Path(__file__).resolve().parents[2] / "validator"
GOLDEN = VALIDATOR / "fixtures" / "golden" / "regression_new_issue"


def call(name, args, i):
    return NS(type="function_call", name=name, call_id=f"call_{i}",
              arguments=args if isinstance(args, str) else json.dumps(args))


def response(*output, status="completed", n=[0]):  # noqa: B006 - a counter for unique response ids
    n[0] += 1
    usage = NS(input_tokens=10, output_tokens=5, input_tokens_details=NS(cached_tokens=2),
               output_tokens_details=NS(reasoning_tokens=1))
    return NS(id=f"resp_{n[0]}", output=list(output), status=status, usage=usage,
              incomplete_details=None, error=None)


def text_message(text, kind="output_text"):
    part = NS(type=kind, text=text) if kind == "output_text" else NS(type=kind, refusal=text)
    return NS(type="message", content=[part])


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.responses = NS(create=self._create)

    def _create(self, **kw):
        self.requests.append(kw)
        return self.script.pop(0)


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.chdir(VALIDATOR)
    req = contracts.load_validated(GOLDEN / "request.yaml", "validation_request")
    brief = load_brief(GOLDEN / "expected" / "iter-1" / "brief.json")
    work = work_list(brief)
    src = (VALIDATOR / req["model"]["path"]).read_text(encoding="utf-8")
    return req, brief, work, current_parameters(req, Path(".")), src


def submit(changes):
    return {"changes": changes, "code_edit": None, "tradeoffs": [], "alternatives": [], "assumptions": [],
            "unresolved": []}


def change(param, old, new, ids):
    return {"parameter": param, "old": old, "new": new, "issue_ids": ids, "reason": "r", "protects": []}


def test_loop_tools_guard_feedback_and_accept(setup, tmp_path):
    req, brief, work, params, src = setup
    wid = next(i["issue_id"] for i in work.issues if i["rule"]["id"] == "W-01.1")
    client = FakeClient([
        response(call("render_views", {"views": ["top"]}, 1),
                 call("measure_line", {"point_mm": [0, 0, 35], "direction": [0, 1, 0]}, 2)),
        response(call("submit_proposal", submit([change("dowel_depth", 32.0, 30.0, [wid])]), 3)),
        response(call("submit_proposal", "{not json", 4)),
        response(call("submit_proposal", submit([change("pocket_w", 48.52, 46.0, [wid])]), 5)),
    ])
    prop = OpenAIProposer(client=client, brief=brief, log_dir=tmp_path).propose(req, work, params, src)
    assert prop.parameters == {"pocket_w": 46.0}

    first = client.requests[0]
    assert first["model"] == "gpt-5" and first["reasoning"] == {"effort": "high"}
    assert first["previous_response_id"] is None and first["store"] is True
    assert "designer agent" in first["instructions"] and "Read the brief in this order" in first["instructions"]
    assert all(t["type"] == "function" and t["parameters"]["additionalProperties"] is False for t in first["tools"])
    assert [c["type"] for c in first["input"][0]["content"]] == ["input_text", "input_image"]
    assert first["input"][0]["content"][1]["image_url"].startswith("data:image/png;base64,")

    # follow-ups chain on the previous response and send only the function outputs
    second = client.requests[1]
    assert second["previous_response_id"].startswith("resp_")
    outs = second["input"]
    assert [o["call_id"] for o in outs] == ["call_1", "call_2"]
    assert [p["type"] for p in outs[0]["output"]] == ["input_text", "input_image"]  # the render comes back as an image
    assert json.loads(outs[1]["output"][0]["text"])["material_segments"][0]["length_mm"] == 0.74

    rejected = client.requests[2]["input"][0]["output"][0]["text"]
    assert rejected.startswith("ERROR: ") and "locked" in rejected
    bad_json = client.requests[3]["input"][0]["output"][0]["text"]
    assert bad_json.startswith("ERROR: invalid input")

    log = [json.loads(line) for line in (tmp_path / "log.jsonl").read_text().splitlines()]
    assert log[0]["provider"] == "OpenAIProposer" and log[-1]["event"] == "submitted"
    assert log[-1]["usage"]["cached_tokens"] == 8


def test_refusal_incomplete_and_no_submission(setup):
    req, brief, work, params, src = setup
    with pytest.raises(ProposerError, match="declined"):
        OpenAIProposer(client=FakeClient([response(text_message("no", "refusal"))]), brief=brief).propose(
            req, work, params, src)
    with pytest.raises(ProposerError, match="incomplete"):
        OpenAIProposer(client=FakeClient([response(status="incomplete")]), brief=brief).propose(req, work, params, src)
    idle = [response(text_message("done")) for _ in range(3)]
    client = FakeClient(idle)
    with pytest.raises(ProposerError, match="without calling submit_proposal"):
        OpenAIProposer(client=client, brief=brief).propose(req, work, params, src)
    assert client.requests[1]["input"] == [{"role": "user", "content": "Finish by calling submit_proposal."}]


def test_missing_key_is_a_clean_error(setup, monkeypatch):
    req, brief, work, params, src = setup
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ProposerError, match="OPENAI_API_KEY"):
        OpenAIProposer(brief=brief).propose(req, work, params, src)
