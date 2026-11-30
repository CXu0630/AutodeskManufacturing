"""Token usage summed over every API call of one proposal (AgentBase.usage and .calls), with scripted clients."""

from types import SimpleNamespace as NS

from test_claude import FakeClient as ClaudeFake
from test_claude import change, message, setup, submit, tool_use  # noqa: F401 - setup is a fixture
from test_openai import FakeClient as OpenAIFake
from test_openai import call, response

from dfm_designer.claude_proposer import ClaudeProposer
from dfm_designer.openai_proposer import OpenAIProposer


def wall(work):
    return next(i["issue_id"] for i in work.issues if i["rule"]["id"] == "W-01.1")


def test_openai_usage_is_summed_over_calls(setup):  # noqa: F811 - the imported fixture
    req, brief, work, params, src = setup
    client = OpenAIFake([
        response(call("render_views", {"views": ["top"]}, 1)),
        response(call("submit_proposal", submit([change("pocket_w", 48.52, 46.0, [wall(work)])]), 2)),
    ])
    agent = OpenAIProposer(client=client, brief=brief)
    agent.propose(req, work, params, src)
    # each scripted response: input 10 (2 cached), output 5 (1 reasoning)
    assert agent.calls == 2
    assert agent.usage == {"input_tokens": 20, "output_tokens": 10, "cached_tokens": 4, "reasoning_tokens": 2}


def test_openai_missing_usage_fields_count_as_zero():
    agent = OpenAIProposer(brief={})
    agent._count_usage(None)
    agent._count_usage(NS(input_tokens=7, output_tokens=None))
    assert agent.calls == 2
    assert agent.usage == {"input_tokens": 7, "output_tokens": 0, "cached_tokens": 0, "reasoning_tokens": 0}


def test_claude_usage_is_summed_over_calls(setup):  # noqa: F811 - the imported fixture
    req, brief, work, params, src = setup
    cached = message(tool_use("submit_proposal", submit([change("pocket_w", 48.52, 46.0, [wall(work)])]), 2))
    cached.usage = NS(input_tokens=3, output_tokens=40, cache_read_input_tokens=900)  # no cache_creation field
    client = ClaudeFake([message(tool_use("render_views", {"views": ["top"]}, 1)), cached])
    agent = ClaudeProposer(client=client, brief=brief)
    agent.propose(req, work, params, src)
    assert agent.calls == 2
    assert agent.usage == {"input_tokens": 13, "output_tokens": 45, "cache_read_input_tokens": 900,
                           "cache_creation_input_tokens": 0}
