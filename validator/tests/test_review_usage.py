"""Review loops add every API call's token counts to an optional usage dict (scripted clients, no API calls)."""

import json
from types import SimpleNamespace as NS

import pytest

from cnc_dfm_review import ReviewError, claude_loop, openai_loop
from cnc_dfm_review.agent import add_usage


class FakeSession:
    """Session stand-in: the first tool call is rejected, the second accepted with a review doc."""

    def __init__(self):
        self.req = {"request_id": "r1"}
        self.n = 0

    def run(self, name, args):
        self.n += 1
        return ("accepted", False, {"doc": 1}) if self.n > 1 else ("rejected", True, None)


def oa_response(i, usage):
    out = [NS(type="function_call", name="submit_review", call_id=f"c{i}", arguments=json.dumps({}))]
    return NS(id=f"resp_{i}", status="completed", output=out, incomplete_details=None, error=None, usage=usage)


class FakeOpenAI:
    def __init__(self, script):
        self.script = list(script)
        self.responses = NS(create=lambda **kw: self.script.pop(0))


def cl_message(i, usage):
    return NS(content=[NS(type="tool_use", id=f"t{i}", name="submit_review", input={})], stop_reason="tool_use",
              stop_details=None, usage=usage)


class FakeClaude:
    def __init__(self, script):
        self.script = list(script)
        self.beta = NS(messages=NS(stream=self._stream))

    def _stream(self, **kw):
        msg = self.script.pop(0)

        class Ctx:
            def __enter__(self):
                return NS(get_final_message=lambda: msg)

            def __exit__(self, *a):
                return False

        return Ctx()


def test_add_usage_counts_calls_and_treats_missing_as_zero():
    acc = {}
    add_usage(acc, input_tokens=5, output_tokens=None)
    add_usage(acc, input_tokens=1)
    assert acc == {"calls": 2, "input_tokens": 6, "output_tokens": 0}
    add_usage(None, input_tokens=5)  # no accumulator: nothing to do


def test_openai_loop_sums_usage():
    u = NS(input_tokens=100, output_tokens=30, input_tokens_details=NS(cached_tokens=60),
           output_tokens_details=NS(reasoning_tokens=20))
    acc = {}
    doc = openai_loop.run(FakeSession(), "sys", "brief", client=FakeOpenAI([oa_response(1, u), oa_response(2, u)]),
                          usage=acc)
    assert doc == {"doc": 1}
    assert acc == {"calls": 2, "input_tokens": 200, "output_tokens": 60, "cached_tokens": 120, "reasoning_tokens": 40}


def test_openai_loop_without_usage_details():
    acc = {}
    openai_loop.run(FakeSession(), "sys", "brief",
                    client=FakeOpenAI([oa_response(1, None), oa_response(2, NS(input_tokens=4, output_tokens=2))]),
                    usage=acc)
    assert acc == {"calls": 2, "input_tokens": 4, "output_tokens": 2, "cached_tokens": 0, "reasoning_tokens": 0}


def test_claude_loop_sums_usage_and_keeps_it_on_failure():
    full = NS(input_tokens=10, output_tokens=7, cache_read_input_tokens=500, cache_creation_input_tokens=80)
    acc = {}
    claude_loop.run(FakeSession(), "sys", "brief", client=FakeClaude([cl_message(1, full), cl_message(2, NS())]),
                    usage=acc)
    assert acc == {"calls": 2, "input_tokens": 10, "output_tokens": 7, "cache_read_input_tokens": 500,
                   "cache_creation_input_tokens": 80}

    idle = NS(content=[NS(type="text", text="done")], stop_reason="end_turn", stop_details=None,
              usage=NS(input_tokens=1, output_tokens=1))
    acc = {}
    with pytest.raises(ReviewError):
        claude_loop.run(FakeSession(), "sys", "brief", client=FakeClaude([idle] * 3), usage=acc)
    assert acc["calls"] == 3 and acc["input_tokens"] == 3   # the failed review's calls were still paid for
