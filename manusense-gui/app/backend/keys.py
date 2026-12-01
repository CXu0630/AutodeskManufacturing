"""API keys typed into the UI ("API keys" in the top bar), per request. The only keys the GUI uses.

The browser keeps them and sends them as headers on the paid calls only: X-LLM-Provider (openai or claude),
X-LLM-Key, X-Cadena-Key. They're used to build that request's client and then dropped: never stored, logged or
echoed back. The server's environment keys are never used, so every run is billed to the user who started it.
"""
from __future__ import annotations

import re

PROVIDERS = ("openai", "claude")
_KEY = re.compile(r"[\x21-\x7e]{8,400}")   # printable ASCII, no spaces: anything else isn't a key


class KeyError_(ValueError):
    """A missing key, or a header that can't be a key; the message never contains it."""


def _clean(value: str | None) -> str | None:
    v = (value or "").strip()
    if not v:
        return None
    if not _KEY.fullmatch(v):
        raise KeyError_("That API key doesn't look right (it should be one line of letters, digits and symbols).")
    return v


def llm(headers) -> dict:
    """{"provider", "client"}: the user's provider (OpenAI by default) and a client on their key."""
    p = (headers.get("x-llm-provider") or "").strip().lower()
    provider = p if p in PROVIDERS else "openai"
    key = _clean(headers.get("x-llm-key"))
    if not key:
        raise KeyError_('AI fixes and reviews need your API key: add it under "API keys" in the top bar.')
    if provider == "claude":
        import anthropic
        return {"provider": provider, "client": anthropic.Anthropic(api_key=key)}
    import openai
    return {"provider": provider, "client": openai.OpenAI(api_key=key)}


def cadena(headers) -> str:
    key = _clean(headers.get("x-cadena-key"))
    if not key:
        raise KeyError_('Converting CAD and mesh files needs your conversion key: add it under "API keys" in the top bar.')
    return key
