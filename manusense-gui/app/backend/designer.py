"""Fixes from the team designer agent (designer/, package dfm_designer): an LLM answers the validator's brief.

GUI scripts are module-level (`part = ...`), so the designer has no parameters to change and proposes a code
edit: the whole new script. The guard checks it and the candidate must build before it comes back.
Provider: checks.PROVIDER (DFM_PROVIDER: openai by default, needs OPENAI_API_KEY; or claude, ANTHROPIC_API_KEY).
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

from dfm_designer import guard, proposer
from dfm_designer.agent import ProposerError
from dfm_designer.brief import work_list
from dfm_designer.model import current_parameters

from . import checks

LOGS = Path(tempfile.gettempdir()) / "manusense_designer"   # log.jsonl and every image the model saw, per request


def available(p: str = checks.PROVIDER) -> dict:
    """{"ok", "provider", "message"}: whether the server has credentials for provider p (the UI can also send its
    own key, backend/keys.py). Best effort: a Claude login made with `ant auth login` is assumed to work when the
    `ant` CLI is installed."""
    ok = bool(os.environ.get("OPENAI_API_KEY")) if p == "openai" else \
        bool(os.environ.get("ANTHROPIC_API_KEY") or shutil.which("ant")) if p == "claude" else False
    need = {"openai": "OPENAI_API_KEY", "claude": "ANTHROPIC_API_KEY or `ant auth login`"}.get(p, f"a known DFM_PROVIDER, not {p!r}")
    return {"ok": ok, "provider": p,
            "message": None if ok else f"AI fixes and reviews need an API key: add yours under \"API keys\" in the top "
                                       f"bar, or set {need} on the server. Until then, fix the part by hand using each card."}


class FixError(RuntimeError):
    """No usable proposal; the message says why (credentials, API error, guard rejection, nothing to fix)."""


def notes(intents: list[dict], brief: dict | None) -> str:
    """The designer's intent for the LLM: part brief and geometry labels, as given in the UI."""
    lines = []
    if brief:
        lines.append("Part brief: " + "; ".join(f"{k}: {v}" for k, v in brief.items() if v not in (None, "", [])))
    for it in intents or []:
        tgt = it.get("target") or {}
        lines.append(f"Label on {tgt.get('type')} {tgt.get('id')}: {it.get('property')} ({it.get('strictness')})"
                     + (f", {it['extra']}" if it.get("extra") else "") + (f". Why: {it['why']}" if it.get("why") else ""))
    return "\n".join(lines) or "none given"


def propose(code: str, shop: dict, material: str, intent_notes: str, issue_ids: list[str] | None = None,
            usage: dict | None = None, llm: dict | None = None) -> dict:
    """{"code": new script, "proposal": designer_proposal/0 dict}. issue_ids limits the work to those issues.

    usage: optional dict that gets the proposer's provider, model, calls and token counts (backend/llm_usage.py),
    also when it fails. llm: {"provider", "client"} from the UI's API keys (backend/keys.py); None = the server's.
    """
    provider, client = (llm or {}).get("provider") or checks.PROVIDER, (llm or {}).get("client")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            run = checks.validate(code, shop, material, Path(tmp))
        except (checks.ModelError, checks.ShopError) as err:
            raise FixError(f"The validator could not check the part: {err}") from err
        req, brief = run["request"], run["brief"]
        runs = Path(tmp) / "runs"   # the designer compares candidates with this iteration's report
        (runs / req["request_id"] / "iter-1").mkdir(parents=True)
        (runs / req["request_id"] / "iter-1" / "report.json").write_text(json.dumps(run["report"]), encoding="utf-8")
        if issue_ids:
            # Only the chosen issues: the proposer reads the brief as well as the work list, and with the full
            # brief it fixed every issue for a one-card request.
            brief = {**brief, "issues": [i for i in brief["issues"] if i["issue_id"] in set(issue_ids)]}
            intent_notes += ("\nScope: fix only the issues listed. Other issues of this part are out of scope: "
                             "leave them as they are, even when evaluate_candidate reports them as NEW or persisting.")
        work = work_list(brief)
        if not work.actionable or not work.issues:
            raise FixError(f"Nothing for the designer to fix (validator status: {brief['status']}).")
        params = current_parameters(req, Path("."))
        agent = None
        try:
            agent = proposer.PROPOSERS[provider](client=client, brief=brief, notes=intent_notes, log_dir=LOGS / req["request_id"],
                                                 model=None, effort="high", max_turns=40, runs_dir=runs)
            prop = agent.propose(req, work, params, code)
            guard.check(prop, work, params, code, req["model"]["entrypoint"])
        except (ProposerError, guard.GuardError) as err:
            raise FixError(str(err)) from err
        finally:
            if usage is not None and agent is not None:
                usage.update(getattr(agent, "usage", {}), provider=provider, model=getattr(agent, "model", None),
                             calls=getattr(agent, "calls", 0))
    if prop.empty:
        raise FixError("The designer proposed no change: " + "; ".join(prop.unresolved or ["no reason given"]))
    return {"code": prop.code_edit.source if prop.code_edit else code, "proposal": prop.to_dict(code, "part.py")}
