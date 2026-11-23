"""Deterministic checks on a proposal before it goes back to the validator. The LLM proposes; this decides.

What the guard cannot see in a code edit (e.g. a locked hole moved by a changed literal inside the function) is
caught one step later: the validator re-binds every critical feature and flags locked values that changed as a
critical regression, which is always blocking.
"""

from .brief import WorkList
from .model import entrypoint_defaults
from .proposal import CodeEdit, Proposal


class GuardError(ValueError):
    """The proposal breaks a hard constraint and must not be sent to the validator."""


def _cites(what: str, issue_ids: list[str], known: set[str]) -> list[str]:
    if not issue_ids:
        return [f"{what}: cites no brief issue"]
    unknown = set(issue_ids) - known
    return [f"{what}: cites issues not in the brief: {sorted(unknown)}"] if unknown else []


def _check_code_edit(edit: CodeEdit, work: WorkList, original: str, entrypoint: str, known: set[str]) -> list[str]:
    problems = _cites("code edit", edit.issue_ids, known)
    if edit.source == original:
        return problems + ["code edit: source unchanged"]
    try:
        new_defaults = entrypoint_defaults(edit.source, entrypoint)
    except SyntaxError as err:
        return problems + [f"code edit: does not parse: {err.msg} (line {err.lineno})"]
    except ValueError as err:
        return problems + [f"code edit: {err}"]
    old_defaults = entrypoint_defaults(original, entrypoint)
    for p in sorted(work.locked_parameters & old_defaults.keys()):
        if p not in new_defaults:
            problems.append(f"code edit: removes locked parameter {p}")
        elif new_defaults[p] != old_defaults[p]:
            problems.append(f"code edit: changes the default of locked parameter {p}")
    return problems


def check(proposal: Proposal, work: WorkList, parameters: dict, original_source: str, entrypoint: str) -> None:
    """Raise GuardError listing every violation.

    `parameters` are the model's current effective values (defaults + request overrides) for the original source.
    With a code edit, parameter changes are checked against the edited source's entrypoint.
    """
    known = {i["issue_id"] for i in work.issues}
    problems = []

    available = set(parameters)
    if proposal.code_edit is not None:
        problems += _check_code_edit(proposal.code_edit, work, original_source, entrypoint, known)
        try:
            available = set(entrypoint_defaults(proposal.code_edit.source, entrypoint))
        except (SyntaxError, ValueError):
            available = set()  # already reported

    seen = set()
    for c in proposal.changes:
        if c.parameter in seen:
            problems.append(f"{c.parameter}: changed twice")
        seen.add(c.parameter)
        if c.parameter in work.locked_parameters:
            problems.append(f"{c.parameter}: drives a locked critical feature")
        if c.parameter not in available:
            problems.append(f"{c.parameter}: not a parameter of the model's entrypoint")
        elif c.parameter in parameters and c.old != parameters[c.parameter]:
            problems.append(f"{c.parameter}: proposal says old={c.old!r}, model has {parameters[c.parameter]!r}")
        elif c.parameter not in parameters and c.old is not None:
            problems.append(f"{c.parameter}: new in the code edit, so old must be None")
        if c.new == c.old:
            problems.append(f"{c.parameter}: no change")
        problems += _cites(c.parameter, c.issue_ids, known)

    if len(proposal.alternatives) > 2:
        problems.append("more than 2 alternatives")
    if problems:
        raise GuardError("proposal rejected:\n  " + "\n  ".join(problems))
