"""The review loop on the OpenAI Responses API (gpt-5), as the designer's openai_proposer.py does: conversation
state kept server-side with previous_response_id (store=True), so each request sends only the new tool outputs."""

from __future__ import annotations

import json

import openai

from .agent import SUBMIT, TOOLS, ReviewError, log_event

MODEL = "gpt-5"
FUNCTIONS = [{"type": "function", "name": t["name"], "description": t["description"],
              "parameters": t["input_schema"], "strict": False} for t in TOOLS]


def run(s, system: str, briefing: str, client=None, model=None, effort="high", max_turns=30, log=None) -> dict:
    try:
        client = client or openai.OpenAI()
    except openai.OpenAIError as err:  # raised when OPENAI_API_KEY is not set
        raise ReviewError(f"no OpenAI credentials: set OPENAI_API_KEY ({err})") from err
    items = [{"role": "user", "content": briefing}]
    previous, nudges = None, 0
    for turn in range(1, max_turns + 1):
        try:
            resp = client.responses.create(
                model=model or MODEL, instructions=system, input=items, tools=FUNCTIONS,
                reasoning={"effort": effort}, previous_response_id=previous, store=True,
                prompt_cache_key=f"dfm-review-{s.req['request_id']}",
            )
        except openai.AuthenticationError as err:
            raise ReviewError(f"OpenAI credentials rejected: {err}") from err
        except openai.APIStatusError as err:  # the SDK has already retried 429 / 5xx
            raise ReviewError(f"OpenAI API error {err.status_code}: {err.message}") from err
        except openai.APIConnectionError as err:
            raise ReviewError(f"cannot reach the OpenAI API: {err}") from err
        previous = resp.id
        msgs = [c for o in resp.output if o.type == "message" for c in o.content]
        log_event(log, {"turn": turn, "status": resp.status,
                        "text": [c.text for c in msgs if c.type == "output_text"]})
        refusals = [c.refusal for c in msgs if c.type == "refusal"]
        if refusals:
            raise ReviewError(f"model declined: {' '.join(refusals)}")
        if resp.status != "completed":
            raise ReviewError(f"response {resp.status}: {resp.incomplete_details or resp.error}")
        calls = [o for o in resp.output if o.type == "function_call"]
        if not calls:
            nudges += 1
            if nudges > 2:
                raise ReviewError(f"model stopped without calling {SUBMIT}")
            items = [{"role": "user", "content": f"Finish by calling {SUBMIT}."}]
            continue
        items, done = [], None
        for call in calls:
            try:
                args = json.loads(call.arguments or "{}")
            except json.JSONDecodeError as err:
                args = f"<invalid JSON: {err}>"
            text, is_error, doc = s.run(call.name, args)
            log_event(log, {"tool": call.name, "input": args, "error": is_error, "result": text[:4000]})
            done = done or doc
            items.append({"type": "function_call_output", "call_id": call.call_id,
                          "output": ("ERROR: " if is_error else "") + text})
        if done is not None:
            return done
    raise ReviewError(f"no accepted review within {max_turns} turns")
