"""ClaudeProposer: the designer loop on the Anthropic Messages API (claude-opus-5-5).

Streaming with adaptive thinking, effort control, server-side refusal fallback and prompt caching. Tools use eager
input streaming, so the API does not validate their inputs; agent.run_tool validates every call against its schema.
"""

from __future__ import annotations

import base64

import anthropic

from .agent import SUBMIT, TOOLS, AgentBase, ProposerError, system_prompt
from .brief import WorkList
from .proposal import Proposal

MODEL = "claude-opus-5-5"
CLAUDE_TOOLS = [{**t, "eager_input_streaming": True} for t in TOOLS]


def _image(png: bytes) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                        "data": base64.standard_b64encode(png).decode()}}


class ClaudeProposer(AgentBase):
    usage_keys = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")

    def __init__(self, **kwargs):
        kwargs["model"] = kwargs.get("model") or MODEL
        super().__init__(**kwargs)

    def propose(self, request: dict, work: WorkList, parameters: dict, model_source: str) -> Proposal:
        ws, text, png = self.start(request, work, parameters, model_source)
        client = self.client or anthropic.Anthropic()
        messages = [{"role": "user", "content": [{"type": "text", "text": text}, _image(png)]}]
        system = [{"type": "text", "text": system_prompt()}]
        nudges = 0

        for turn in range(1, self.max_turns + 1):
            try:
                with client.beta.messages.stream(
                    model=self.model, max_tokens=64000, system=system, tools=CLAUDE_TOOLS, messages=messages,
                    output_config={"effort": self.effort}, cache_control={"type": "ephemeral"},
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                ) as stream:
                    msg = stream.get_final_message()
            except anthropic.AuthenticationError as err:
                raise ProposerError(f"Anthropic credentials rejected: {err}") from err
            except TypeError as err:  # the SDK raises this when no credential is configured at all
                if "authentication" not in str(err):
                    raise
                raise ProposerError("no Anthropic credentials: set ANTHROPIC_API_KEY, or run `ant auth login`") from err
            except anthropic.APIStatusError as err:  # the SDK has already retried 429 / 5xx
                raise ProposerError(f"Anthropic API error {err.status_code}: {err.message}") from err
            except anthropic.APIConnectionError as err:
                raise ProposerError(f"cannot reach the Anthropic API: {err}") from err
            self._count(**{k: getattr(msg.usage, k, 0) for k in self.usage_keys})
            self._log({"event": "response", "turn": turn, "stop_reason": msg.stop_reason,
                       "text": [b.text for b in msg.content if b.type == "text"]})

            if msg.stop_reason == "refusal":
                details = getattr(msg, "stop_details", None)
                raise ProposerError(f"model declined: {getattr(details, 'category', None)} "
                                    f"{getattr(details, 'explanation', '')}")
            if msg.stop_reason == "max_tokens":
                raise ProposerError("response hit max_tokens; a tool call may be truncated")
            messages.append({"role": "assistant", "content": msg.content})
            if msg.stop_reason == "pause_turn":
                continue

            calls = [b for b in msg.content if b.type == "tool_use"]
            if not calls:
                nudges += 1
                if nudges > 2:
                    raise ProposerError(f"model stopped without calling {SUBMIT}")
                messages.append({"role": "user", "content": f"Finish by calling {SUBMIT}."})
                continue

            results, proposal = [], None
            for call in calls:
                out = self.run_tool(ws, request, work, parameters, call.name, call.input)
                proposal = proposal or out.proposal
                results.append({"type": "tool_result", "tool_use_id": call.id, "is_error": out.is_error,
                                "content": [{"type": "text", "text": out.text}] + [_image(p) for p in out.images]})
            if proposal is not None:
                self._log({"event": "submitted", "turn": turn, "usage": self.usage})
                return proposal
            messages.append({"role": "user", "content": results})

        raise ProposerError(f"no accepted proposal within {self.max_turns} turns")
