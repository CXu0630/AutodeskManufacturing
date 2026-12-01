"""API keys typed into the UI ("API keys" in the top bar), per request.

The browser keeps them and sends them as headers on the paid calls only: X-LLM-Provider (openai or claude),
X-LLM-Key, X-Cadena-Key. They're used to build that request's client and then dropped: never stored, logged or
echoed back. Without a header, the server's environment applies (OPENAI_API_KEY, ANTHROPIC_API_KEY, CADENA_API_KEY).
"""
from __future__ import annotations

import re

from . import checks

PROVIDERS = ("openai", "claude")
_KEY = re.compile(r"[\x21-\x7e]{8,400}")   # printable ASCII, no spaces: anything else isn't a key


class KeyError_(ValueError):
    """A header that can't be a key; the message never contains it."""


def _clean(value: str | None) -> str | None:
    v = (value or "").strip()
    if not v:
        return None
    if not _KEY.fullmatch(v):
        raise KeyError_("That API key doesn't look right (it should be one line of letters, digits and symbols).")
    return v


def llm(headers) -> dict:
    """{"provider", "client"}: the UI's provider and a client on its key, or the server's provider and None (the
    loops then build their own client from the environment)."""
    p = (headers.get("x-llm-provider") or "").strip().lower()
    provider = p if p in PROVIDERS else checks.PROVIDER
    key = _clean(headers.get("x-llm-key"))
    if not key:
        return {"provider": provider, "client": None}
    if provider == "claude":
        import anthropic
        return {"provider": provider, "client": anthropic.Anthropic(api_key=key)}
    import openai
    return {"provider": provider, "client": openai.OpenAI(api_key=key)}


def cadena(headers) -> str | None:
    return _clean(headers.get("x-cadena-key"))
