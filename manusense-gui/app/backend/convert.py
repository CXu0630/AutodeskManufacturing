"""Upload a CAD or mesh file and get a CadQuery program: the team conversion service (cadena-cadquery-conversion,
CADENA on Modal) through its client. Needs a key: the UI's (X-Cadena-Key) or CADENA_API_KEY. A job takes ~30 s warm, ~2 min cold; the UI polls.
"""
from __future__ import annotations

import base64
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "cadena-cadquery-conversion"))
import cadena_client as cc  # noqa: E402

MAX_BYTES = 50 * 1024 * 1024   # the service's limit


class ConvertError(RuntimeError):
    """The file was rejected or the conversion failed; the message says why."""


def available() -> dict:
    """Whether the server has a key; the UI can also send its own (backend/keys.py)."""
    ok = bool(os.environ.get(cc.KEY_ENV, "").strip())
    return {"ok": ok, "formats": sorted(cc.SUFFIXES),
            "message": None if ok else "Converting CAD and mesh files needs a conversion key: add yours under "
                                       "\"API keys\" in the top bar. CadQuery .py files open without it."}


def start(name: str, data_b64: str, api_key: str | None = None) -> str:
    """Submit the file; returns the job id."""
    suffix = Path(name).suffix.lower()
    if suffix not in cc.SUFFIXES:
        raise ConvertError(f"{name}: can't convert this type; use one of {' '.join(sorted(cc.SUFFIXES))}, or a .py file")
    data = base64.b64decode(data_b64 or "", validate=False)
    if not data or len(data) > MAX_BYTES:
        raise ConvertError(f"{name}: empty or over 50 MB")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"upload{suffix}"   # not the user's file name: it goes to the service
        path.write_bytes(data)
        try:
            return cc.submit(path, api_key)
        except cc.ConversionError as e:
            raise ConvertError(str(e)) from e


def poll(job_id: str, api_key: str | None = None) -> dict:
    """The job's status; with the program (`code`) and the deviation report once done."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", job_id):   # it goes into the service URL with our key
        raise ConvertError("bad job id")
    try:
        job = cc.status(job_id, api_key)
    except cc.ConversionError as e:
        raise ConvertError(str(e)) from e
    out = {"status": job["status"], "stage": job.get("stage"), "error": job.get("error")}
    if job["status"] == "done":
        res = job["result"]
        out.update(code=res["cadquery_mm_py"], report=res.get("report") or {})
    return out
