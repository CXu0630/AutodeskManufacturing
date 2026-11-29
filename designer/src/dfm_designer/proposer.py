"""Proposers turn a work list into a Proposal."""

from typing import Protocol

from .brief import WorkList
from .proposal import Proposal


class Proposer(Protocol):
    def propose(self, request: dict, work: WorkList, parameters: dict, model_source: str) -> Proposal: ...


class NoChangeProposer:
    """Proposes nothing and lists every issue as unresolved. Lets the pipeline run end to end without an LLM."""

    def __init__(self, **_):
        pass

    def propose(self, request: dict, work: WorkList, parameters: dict, model_source: str) -> Proposal:
        return Proposal(
            request_id=request["request_id"],
            iteration=request["iteration"],
            unresolved=[f"{i['issue_id']}: no proposer configured" for i in work.issues],
        )


def _openai(**kwargs):
    from .openai_proposer import OpenAIProposer  # provider SDKs are imported only when used

    return OpenAIProposer(**kwargs)


def _claude(**kwargs):
    from .claude_proposer import ClaudeProposer

    return ClaudeProposer(**kwargs)


PROPOSERS = {"none": NoChangeProposer, "openai": _openai, "claude": _claude}
LLM = ("openai", "claude")
