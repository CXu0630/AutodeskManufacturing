"""ClaudeProposer loop driven by a scripted fake client: tools run for real, the model's turns are canned."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from cnc_dfm import contracts

from dfm_designer.agent import TOOLS, ProposerError
from dfm_designer.brief import load_brief, work_list
from dfm_designer.claude_proposer import ClaudeProposer
from dfm_designer.model import current_parameters

VALIDATOR = Path(__file__).resolve().parents[2] / "validator"
GOLDEN = VALIDATOR / "fixtures" / "golden" / "regression_new_issue"


def tool_use(name, args, i):
    return NS(type="tool_use", id=f"toolu_{i}", name=name, input=args)


def message(*blocks, stop="tool_use"):
    usage = NS(input_tokens=10, output_tokens=5, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    return NS(content=list(blocks), stop_reason=stop, usage=usage, stop_details=None)


class FakeClient:
    """client.beta.messages.stream(...) returns the next scripted message and records the request."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.beta = NS(messages=NS(stream=self._stream))

    def _stream(self, **kw):
        self.requests.append(json.loads(json.dumps(kw, default=lambda o: getattr(o, "__dict__", str(o)))))
        msg = self.script.pop(0)

        class Ctx:
            def __enter__(self):
                return NS(get_final_message=lambda: msg)

            def __exit__(self, *a):
                return False

        return Ctx()


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.chdir(VALIDATOR)  # request paths are relative to validator/
    req = contracts.load_validated(GOLDEN / "request.yaml", "validation_request")
    brief = load_brief(GOLDEN / "expected" / "iter-1" / "brief.json")
    work = work_list(brief)
    src = (VALIDATOR / req["model"]["path"]).read_text(encoding="utf-8")
    return req, brief, work, current_parameters(req, Path(".")), src


def wall_issue(work):
    return next(i["issue_id"] for i in work.issues if i["rule"]["id"] == "W-01.1")


def change(param, old, new, ids):
    return {"parameter": param, "old": old, "new": new, "issue_ids": ids, "reason": "r", "protects": []}


def submit(changes, code_edit=None):
    return {"changes": changes, "code_edit": code_edit, "tradeoffs": ["t"], "alternatives": [],
            "assumptions": [], "unresolved": []}


def test_loop_tools_guard_feedback_and_accept(setup, tmp_path):
    req, brief, work, params, src = setup
    wid = wall_issue(work)
    client = FakeClient([
        message(tool_use("render_views", {"views": ["top"]}, 1),
                tool_use("measure_line", {"point_mm": [0, 0, 35], "direction": [0, 1, 0]}, 2)),
        message(tool_use("evaluate_candidate", {"changes": {"pocket_w": 46.0}}, 3)),
        message(tool_use("submit_proposal", submit([change("dowel_depth", 32.0, 30.0, [wid])]), 4)),
        message(tool_use("submit_proposal", submit([change("pocket_w", 48.52, 46.0, [wid])]), 5)),
    ])
    p = ClaudeProposer(client=client, brief=brief, log_dir=tmp_path)
    prop = p.propose(req, work, params, src)

    assert prop.parameters == {"pocket_w": 46.0}
    assert len(client.requests) == 4

    first = client.requests[0]
    assert first["model"] == "claude-opus-5-5"
    assert first["output_config"] == {"effort": "high"}
    assert first["fallbacks"] == "default" and first["betas"] == ["server-side-fallback-2026-07-01"]
    assert all(t["eager_input_streaming"] for t in first["tools"])
    assert [b["type"] for b in first["messages"][0]["content"]] == ["text", "image"]  # briefing + initial render

    # turn 2 carries both results of turn 1: an image and the 0.74 mm wall measurement
    results = client.requests[1]["messages"][-1]["content"]
    assert [r["is_error"] for r in results] == [False, False]
    assert results[0]["content"][1]["type"] == "image"
    assert json.loads(results[1]["content"][0]["text"])["material_segments"][0]["length_mm"] == 0.74

    # the locked change was rejected and the reason went back to the model
    rejected = client.requests[3]["messages"][-1]["content"][0]
    assert rejected["is_error"] and "locked" in rejected["content"][0]["text"]

    log = [json.loads(line) for line in (tmp_path / "log.jsonl").read_text().splitlines()]
    assert log[-1]["event"] == "submitted"
    assert len(list(tmp_path.glob("view-*.png"))) == 2  # initial render + render_views


def test_code_edit_submission_uses_draft(setup):
    req, brief, work, params, src = setup
    wid = wall_issue(work)
    client = FakeClient([
        message(tool_use("edit_source", {"old_str": "tap_x=-30.0):", "new_str": "tap_x=-30.0, pocket_l=40.0):"}, 1),
                tool_use("edit_source", {"old_str": ".rect(40, pocket_w)", "new_str": ".rect(pocket_l, pocket_w)"}, 2)),
        message(tool_use("build_part", {"use_draft": True, "changes": {"pocket_l": 38.0}}, 3)),
        message(tool_use("submit_proposal", submit([change("pocket_l", None, 38.0, [wid])],
                                                   {"issue_ids": [wid], "reason": "r", "protects": []}), 4)),
    ])
    prop = ClaudeProposer(client=client, brief=brief).propose(req, work, params, src)
    assert prop.code_edit is not None and "pocket_l=40.0" in prop.code_edit.source
    assert prop.parameters == {"pocket_l": 38.0}


def test_invalid_input_and_unknown_tool_are_errors(setup):
    req, brief, work, params, src = setup
    client = FakeClient([
        message(tool_use("section_view", {"axis": "q", "offsets": [0]}, 1), tool_use("rm_rf", {}, 2)),
        message(tool_use("submit_proposal", submit([]), 3)),
    ])
    prop = ClaudeProposer(client=client, brief=brief).propose(req, work, params, src)
    assert prop.empty
    errs = client.requests[1]["messages"][-1]["content"]
    assert errs[0]["is_error"] and "invalid input" in errs[0]["content"][0]["text"]
    assert errs[1]["is_error"] and "unknown tool" in errs[1]["content"][0]["text"]


def test_refusal_and_no_submission(setup):
    req, brief, work, params, src = setup
    with pytest.raises(ProposerError, match="declined"):
        ClaudeProposer(client=FakeClient([message(stop="refusal")]), brief=brief).propose(req, work, params, src)
    done = [message(NS(type="text", text="done"), stop="end_turn")] * 3
    with pytest.raises(ProposerError, match="without calling submit_proposal"):
        ClaudeProposer(client=FakeClient(done), brief=brief).propose(req, work, params, src)


def test_tool_schemas_are_closed():
    for t in TOOLS:
        assert t["input_schema"]["additionalProperties"] is False
