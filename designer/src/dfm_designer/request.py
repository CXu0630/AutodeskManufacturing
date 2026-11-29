"""Writing the next ValidationRequest (validator/schemas/validation_request.schema.json) from a proposal."""

import copy
from pathlib import Path

import yaml
from cnc_dfm import contracts

from .proposal import Proposal


def iteration_dir(request: dict, iteration: int) -> Path:
    """runs/<request_id>/iter-<n>, relative to the validator's working directory."""
    return Path("runs") / request["request_id"] / f"iter-{iteration}"


def next_request(request: dict, proposal: Proposal) -> tuple[dict, str | None]:
    """The next request, and the edited model source to write at its model.path (None if the model file is unchanged).

    Same request_id, iteration + 1, previous_report set, parameter overrides merged. With a code edit, model.path
    points at runs/<id>/iter-<n+1>/model.py; the original model file is never overwritten.
    """
    n = request["iteration"]
    out = copy.deepcopy(request)
    out["iteration"] = n + 1
    out["previous_report"] = (iteration_dir(request, n) / "report.json").as_posix()
    out["model"]["parameters"] = {**(request["model"].get("parameters") or {}), **proposal.parameters}
    source = None
    if proposal.code_edit is not None:
        out["model"]["path"] = (iteration_dir(request, n + 1) / "model.py").as_posix()
        source = proposal.code_edit.source
    return contracts.validate(out, "validation_request", "next request"), source


def write(request: dict, source: str | None, out: Path) -> None:
    """Write the request YAML, and the edited model at the request's model.path (relative to the cwd)."""
    if source is not None:
        model = Path(request["model"]["path"])
        model.parent.mkdir(parents=True, exist_ok=True)
        model.write_text(source, encoding="utf-8")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump(request, sort_keys=False), encoding="utf-8")
