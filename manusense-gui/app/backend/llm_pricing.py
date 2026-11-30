"""LLM prices in USD per 1M tokens, to report what one generation (a designer fix or a validator review) cost.

Only models with a checked price are listed. Any other model gets cost_usd None and price_note "price not in
table": never guess a price.
"""
from __future__ import annotations

PRICES = {
    # https://developers.openai.com/docs/models/gpt-5, checked 2026-11-30
    "gpt-5": {"input": 1.25, "cached_input": 0.125, "output": 10.00},
}


def cost_usd(model: str | None, input_tokens: int, cached_input_tokens: int, output_tokens: int) -> tuple[float | None, str | None]:
    """(cost, price_note). input_tokens includes the cached ones; output_tokens includes reasoning tokens,
    which are billed as output, so neither is counted twice."""
    p = PRICES.get(model or "")
    if p is None:
        return None, "price not in table"
    usd = ((input_tokens - cached_input_tokens) * p["input"] + cached_input_tokens * p["cached_input"]
           + output_tokens * p["output"]) / 1e6
    return round(usd, 6), None
