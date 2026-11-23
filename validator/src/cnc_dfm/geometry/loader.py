"""Load the model: run user Python in a subprocess with a timeout, then read the BREP here (docs/validator.md)."""

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import cadquery as cq

from ..contracts import ContractError


class ModelError(ContractError):
    """The model could not be built or read."""


def load(model: dict, timeout_s: float = 120):
    """(shape, sha256 of the model file, MANUFACTURING_NOTES or None)."""
    path = Path(model["path"])
    if not path.exists():
        raise ModelError(f"model file not found: {path}")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if path.suffix.lower() in (".step", ".stp"):
        return cq.importers.importStep(str(path)).val(), digest, None
    if path.suffix.lower() != ".py":
        raise ModelError(f"unsupported model type {path.suffix}: use a CadQuery .py or a STEP file")
    if not model.get("entrypoint"):
        raise ModelError("model.entrypoint is required for a .py model")
    with tempfile.TemporaryDirectory() as tmp:
        out = str(Path(tmp) / "model.brep")
        cmd = [
            sys.executable,
            "-I",
            "-m",
            "cnc_dfm.geometry._worker",
            str(path.resolve()),
            model["entrypoint"],
            json.dumps(model.get("parameters") or {}),
            out,
        ]
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout_s, cwd=tmp, check=False
            )
        except subprocess.TimeoutExpired as err:
            raise ModelError(f"model did not finish within {timeout_s} s") from err
        if proc.returncode != 0 or not Path(out).exists():
            tail = (proc.stderr or proc.stdout).strip().splitlines()[-5:]
            raise ModelError(f"model failed to build: {' | '.join(tail)}")
        shape = cq.Shape.importBrep(out)
        notes_path = Path(out + ".notes.json")
        notes = json.loads(notes_path.read_text()) if notes_path.exists() else None
    return shape, digest, notes
