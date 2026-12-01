"""Token use and cost of one LLM generation (/api/fix, /api/fix_all, /api/review), in one shape for both providers,
and one CSV row per generation in manusense-gui/runs/llm_usage.csv.

The agents fill a raw dict: provider, model, calls and the provider's own token counts
(validator cnc_dfm_review.agent.add_usage; designer AgentBase.usage and .calls).
"""
from __future__ import annotations

import csv
import threading
from datetime import datetime, timezone
from pathlib import Path

from .llm_pricing import cost_usd

CSV = Path(__file__).resolve().parents[2] / "runs" / "llm_usage.csv"
FIELDS = ["provider", "model", "calls", "input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens",
          "cost_usd", "price_note"]
COLUMNS = ["timestamp", "endpoint", "part", "request_id", "issue_ids", "outcome", *FIELDS]
_lock = threading.Lock()


def block(raw: dict) -> dict | None:
    """The API's usage block, or None if no API call was made.

    input_tokens includes cached_input_tokens and output_tokens includes reasoning_tokens, as OpenAI reports
    them. Claude reports cache reads and writes apart from input_tokens, so they are added in here; it doesn't
    report thinking tokens apart from output, so reasoning_tokens is None.
    """
    if not raw.get("calls"):
        return None
    n = lambda k: int(raw.get(k) or 0)  # noqa: E731
    if raw.get("provider") == "claude":
        cached = n("cache_read_input_tokens")
        inp, reasoning = n("input_tokens") + cached + n("cache_creation_input_tokens"), None
    else:
        cached, inp, reasoning = n("cached_tokens"), n("input_tokens"), n("reasoning_tokens")
    out = n("output_tokens")
    cost, note = cost_usd(raw.get("model"), inp, cached, out)
    return {"provider": raw.get("provider"), "model": raw.get("model"), "calls": n("calls"), "input_tokens": inp,
            "cached_input_tokens": cached, "output_tokens": out, "reasoning_tokens": reasoning,
            "cost_usd": cost, "price_note": note}


def total(*blocks: dict | None) -> dict | None:
    """Usage blocks of one action added up (a review, then a fix); cost None if any part is unpriced."""
    bs = [b for b in blocks if b]
    if len(bs) < 2:
        return bs[0] if bs else None
    out = dict(bs[-1])
    for k in ("calls", "input_tokens", "cached_input_tokens", "output_tokens"):
        out[k] = sum(b[k] or 0 for b in bs)
    out["reasoning_tokens"] = None if any(b["reasoning_tokens"] is None for b in bs) else sum(b["reasoning_tokens"] for b in bs)
    out["cost_usd"] = None if any(b["cost_usd"] is None for b in bs) else sum(b["cost_usd"] for b in bs)
    out["model"] = " + ".join(dict.fromkeys(b["model"] or "?" for b in bs))
    return out


def log(endpoint: str, part: str, request_id: str, issue_ids: list[str], usage: dict, outcome: str,
        path: Path | None = None) -> None:
    """Append one row; writes the header when the file is new."""
    path = path or CSV
    row = {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"), "endpoint": endpoint,
           "part": part, "request_id": request_id, "issue_ids": ";".join(issue_ids), "outcome": outcome,
           **{k: "" if usage[k] is None else usage[k] for k in FIELDS}}
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = not path.exists() or path.stat().st_size == 0
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            if new:
                w.writeheader()
            w.writerow(row)
