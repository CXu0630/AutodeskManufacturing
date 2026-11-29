"""The designer's output for one iteration (docs/system-proposal.md, step 5).

Two kinds of change, usable together:
- parameter changes: new values for the entrypoint's keyword arguments (guarded before sending);
- a code edit: the full edited model source, for fixes no parameter expresses (e.g. adding a fillet the script never
  makes). Parameter changes then apply to the edited source.

The validator never reads this (it sees only the model and the request); it is for the designer review and the GUI.
"""

import difflib
from dataclasses import asdict, dataclass, field


@dataclass
class Change:
    parameter: str
    old: float | int | str | None  # None: a parameter the code edit introduces
    new: float | int | str
    issue_ids: list[str]  # every change cites at least one brief issue
    reason: str  # why this value resolves those issues
    protects: list[str] = field(default_factory=list)  # related rules / preferences this change was chosen to respect


@dataclass
class CodeEdit:
    source: str  # the complete edited model script, not a patch: nothing to mis-apply
    issue_ids: list[str]
    reason: str
    protects: list[str] = field(default_factory=list)

    def diff(self, original: str, path: str = "model.py") -> str:
        return "".join(
            difflib.unified_diff(
                original.splitlines(keepends=True), self.source.splitlines(keepends=True),
                fromfile=f"a/{path}", tofile=f"b/{path}",
            )
        )


@dataclass
class Alternative:
    summary: str
    changes: list[Change]
    why_not: str


@dataclass
class Proposal:
    request_id: str
    iteration: int  # the iteration whose brief this answers
    changes: list[Change] = field(default_factory=list)
    code_edit: CodeEdit | None = None
    tradeoffs: list[str] = field(default_factory=list)
    alternatives: list[Alternative] = field(default_factory=list)  # at most 2
    assumptions: list[str] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)  # issue_ids left alone, each with a reason

    @property
    def parameters(self) -> dict:
        return {c.parameter: c.new for c in self.changes}

    @property
    def empty(self) -> bool:
        return not self.changes and self.code_edit is None

    def to_dict(self, original_source: str | None = None, model_path: str = "model.py") -> dict:
        """JSON form. The code edit is shown as a unified diff against original_source when given."""
        d = {"schema": "designer_proposal/0", **asdict(self)}
        if self.code_edit is not None and original_source is not None:
            d["code_edit"] = {k: v for k, v in d["code_edit"].items() if k != "source"}
            d["code_edit"]["diff"] = self.code_edit.diff(original_source, model_path)
        return d
