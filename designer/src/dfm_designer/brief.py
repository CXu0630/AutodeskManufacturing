"""Reading a generator brief (validator/schemas/generator_brief.schema.json) into what the designer may act on."""

from dataclasses import dataclass, field
from pathlib import Path

from cnc_dfm import contracts

SEVERITY_ORDER = {"blocking": 0, "major": 1, "minor": 2}


def brief_path(request: dict, runs_dir: Path) -> Path:
    """Where the validator wrote the brief for this request's iteration."""
    return Path(runs_dir) / request["request_id"] / f"iter-{request['iteration']}" / "brief.json"


def load_brief(path) -> dict:
    return contracts.load_validated(path, "generator_brief")


@dataclass
class WorkList:
    """The part of a brief the designer acts on. pending_user is deliberately absent: it is never generator work."""

    status: str
    issues: list[dict]
    advisories: list[dict]
    locked_parameters: set[str]
    global_constraints: list[str]
    restore: list[str] = field(default_factory=list)  # "restore CF-…" lines: a lock was broken last iteration

    @property
    def actionable(self) -> bool:
        return self.status == "changes_required"


def work_list(brief: dict) -> WorkList:
    locked = {p for f in brief["constraints"]["locked_features"] for p in f["model_parameters"]}
    global_ = brief["constraints"]["global"]
    return WorkList(
        status=brief["status"],
        issues=sorted(brief["issues"], key=lambda i: (SEVERITY_ORDER[i["severity"]], i["issue_id"])),
        advisories=list(brief.get("advisories", [])),
        locked_parameters=locked,
        global_constraints=global_,
        restore=[g for g in global_ if g.startswith("restore ")],
    )
