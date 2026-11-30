"""The review loop on the Anthropic Messages API (claude-opus-5-5): streaming, effort, server-side refusal fallback,
prompt caching. Tools use eager input streaming, so the API doesn't validate inputs; Session.run validates each."""

from __future__ import annotations

import anthropic

from .agent import SUBMIT, TOOLS, ReviewError, add_usage, log_event

MODEL = "claude-opus-5-5"
CLAUDE_TOOLS = [{**t, "eager_input_streaming": True} for t in TOOLS]


def run(s, system: str, briefing: str, client=None, model=None, effort="high", max_turns=30, log=None,
        usage=None) -> dict:
    client = client or anthropic.Anthropic()
    messages = [{"role": "user", "content": briefing}]
    nudges = 0
    for turn in range(1, max_turns + 1):
        try:
            with client.beta.messages.stream(
                model=model or MODEL, max_tokens=64000, system=[{"type": "text", "text": system}],
                tools=CLAUDE_TOOLS, messages=messages, output_config={"effort": effort},
                cache_control={"type": "ephemeral"}, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.AuthenticationError as err:
            raise ReviewError(f"Anthropic credentials rejected: {err}") from err
        except TypeError as err:  # the SDK raises this when no credential is configured at all
            if "authentication" not in str(err):
                raise
            raise ReviewError("no Anthropic credentials: set ANTHROPIC_API_KEY, or run `ant auth login`") from err
        except anthropic.APIStatusError as err:  # the SDK has already retried 429 / 5xx
            raise ReviewError(f"Anthropic API error {err.status_code}: {err.message}") from err
        except anthropic.APIConnectionError as err:
            raise ReviewError(f"cannot reach the Anthropic API: {err}") from err
        u = getattr(msg, "usage", None)
        add_usage(usage, **{k: getattr(u, k, 0) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                            "cache_creation_input_tokens")})
        log_event(log, {"turn": turn, "stop_reason": msg.stop_reason,
                        "text": [b.text for b in msg.content if b.type == "text"]})
        if msg.stop_reason == "refusal":
            raise ReviewError(f"model declined: {getattr(msg.stop_details, 'category', None)}")
        if msg.stop_reason == "max_tokens":
            raise ReviewError("response hit max_tokens; a tool call may be truncated")
        messages.append({"role": "assistant", "content": msg.content})
        if msg.stop_reason == "pause_turn":
            continue
        calls = [b for b in msg.content if b.type == "tool_use"]
        if not calls:
            nudges += 1
            if nudges > 2:
                raise ReviewError(f"model stopped without calling {SUBMIT}")
            messages.append({"role": "user", "content": f"Finish by calling {SUBMIT}."})
            continue
        results, done = [], None
        for call in calls:
            text, is_error, doc = s.run(call.name, call.input)
            log_event(log, {"tool": call.name, "input": call.input, "error": is_error, "result": text[:4000]})
            done = done or doc
            results.append({"type": "tool_result", "tool_use_id": call.id, "is_error": is_error, "content": text})
        if done is not None:
            return done
        messages.append({"role": "user", "content": results})
    raise ReviewError(f"no accepted review within {max_turns} turns")
