"""OpenAIProposer: the designer loop on the OpenAI Responses API.

Conversation state is kept server-side with previous_response_id (store=True), so each request sends only the new
items: the tool outputs, with any renders included in the function output as images.
"""

from __future__ import annotations

import base64
import json

import openai

from .agent import SUBMIT, TOOLS, AgentBase, ProposerError, system_prompt
from .brief import WorkList
from .proposal import Proposal

MODEL = "gpt-5"
FUNCTIONS = [{"type": "function", "name": t["name"], "description": t["description"],
              "parameters": t["input_schema"], "strict": False} for t in TOOLS]


def _image(png: bytes) -> dict:
    return {"type": "input_image", "detail": "high",
            "image_url": "data:image/png;base64," + base64.standard_b64encode(png).decode()}


class OpenAIProposer(AgentBase):
    usage_keys = ("input_tokens", "output_tokens", "cached_tokens", "reasoning_tokens")

    def __init__(self, **kwargs):
        kwargs["model"] = kwargs.get("model") or MODEL
        super().__init__(**kwargs)

    def propose(self, request: dict, work: WorkList, parameters: dict, model_source: str) -> Proposal:
        ws, text, png = self.start(request, work, parameters, model_source)
        try:
            client = self.client or openai.OpenAI()
        except openai.OpenAIError as err:  # raised when OPENAI_API_KEY is not set
            raise ProposerError(f"no OpenAI credentials: set OPENAI_API_KEY ({err})") from err
        instructions = system_prompt()
        items = [{"role": "user", "content": [{"type": "input_text", "text": text}, _image(png)]}]
        previous, nudges = None, 0

        for turn in range(1, self.max_turns + 1):
            try:
                resp = client.responses.create(
                    model=self.model, instructions=instructions, input=items, tools=FUNCTIONS,
                    reasoning={"effort": self.effort}, previous_response_id=previous, store=True,
                    prompt_cache_key=f"dfm-designer-{request['request_id']}",
                )
            except openai.AuthenticationError as err:
                raise ProposerError(f"OpenAI credentials rejected: {err}") from err
            except openai.APIStatusError as err:  # the SDK has already retried 429 / 5xx
                raise ProposerError(f"OpenAI API error {err.status_code}: {err.message}") from err
            except openai.APIConnectionError as err:
                raise ProposerError(f"cannot reach the OpenAI API: {err}") from err
            previous = resp.id
            self._count_usage(resp.usage)
            texts = [c.text for o in resp.output if o.type == "message" for c in o.content if c.type == "output_text"]
            refusals = [c.refusal for o in resp.output if o.type == "message" for c in o.content if c.type == "refusal"]
            self._log({"event": "response", "turn": turn, "status": resp.status, "text": texts})

            if refusals:
                raise ProposerError(f"model declined: {' '.join(refusals)}")
            if resp.status != "completed":
                raise ProposerError(f"response {resp.status}: {resp.incomplete_details or resp.error}")

            calls = [o for o in resp.output if o.type == "function_call"]
            if not calls:
                nudges += 1
                if nudges > 2:
                    raise ProposerError(f"model stopped without calling {SUBMIT}")
                items = [{"role": "user", "content": f"Finish by calling {SUBMIT}."}]
                continue

            items, proposal = [], None
            for call in calls:
                try:
                    args = json.loads(call.arguments or "{}")
                except json.JSONDecodeError as err:
                    args = f"<invalid JSON: {err}>"
                out = self.run_tool(ws, request, work, parameters, call.name, args)
                proposal = proposal or out.proposal
                output = [{"type": "input_text", "text": ("ERROR: " if out.is_error else "") + out.text}]
                items.append({"type": "function_call_output", "call_id": call.call_id,
                              "output": output + [_image(p) for p in out.images]})
            if proposal is not None:
                self._log({"event": "submitted", "turn": turn, "usage": self.usage})
                return proposal

        raise ProposerError(f"no accepted proposal within {self.max_turns} turns")

    def _count_usage(self, usage) -> None:
        if usage is None:
            self.calls += 1
            return
        self._count(
            input_tokens=getattr(usage, "input_tokens", 0), output_tokens=getattr(usage, "output_tokens", 0),
            cached_tokens=getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", 0),
            reasoning_tokens=getattr(getattr(usage, "output_tokens_details", None), "reasoning_tokens", 0),
        )
