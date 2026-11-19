"""cadena_client.py: convert a CAD or mesh file to a CadQuery program in mm.

One file in, one CadQuery program out, using our hosted CADENA conversion
service. A single file with no dependencies: copy it anywhere and run it with
Python 3.9 or newer.

SETUP
  You need an API key (starts with cdn_). Ask the project owner; keys are sent
  privately. The client reads the key ONLY from the CADENA_API_KEY environment
  variable, never from a command-line argument, because arguments are saved in
  shell history and visible to other processes.

  Set it for the current shell without it appearing on screen:

    macOS / Linux:          read -s CADENA_API_KEY && export CADENA_API_KEY
                            (paste the key, press Enter)
    Windows PowerShell 7:   $env:CADENA_API_KEY = Read-Host -MaskInput

  Don't type `export CADENA_API_KEY=cdn_...` in full: that saves the key in
  your shell history. To keep it across sessions, put the export line in a file
  only you can read (chmod 600) and `source` it.

  Then confirm it works (instant, uses nothing):

    python cadena_client.py --check

COMMAND LINE
  python cadena_client.py PART [-o OUT.py] [--json REPORT.json] [--test] [--timeout SECONDS]
  python cadena_client.py --check

    PART              one file, up to 50 MB (see FORMATS)
    -o, --output      where to write the program (default: PART_cadquery.py next to PART)
    --json            also write the full result: report, raw CADENA program, IoU
    --test            run the whole job flow but return a canned result (see TESTING)
    --check           only check the key and how many jobs it has left today
    --timeout         seconds to wait for the job (default 1800)

  Examples:
    python cadena_client.py bracket.stl
    python cadena_client.py housing.step -o housing.py --json housing_report.json

  It prints progress (queued, normalize, render, rollout, to_cadquery, done),
  then the output path and the deviation from your input. Exit code 0 on
  success, 1 on any error: key not set, invalid or revoked key, wrong file
  type, file too large, daily limit reached, or conversion failed.

FORMATS
  CAD (exact geometry):  .step .stp .iges .igs
  Mesh:                  .stl .obj .ply .off .glb .3mf

  STEP is the best input when you have it. STEP and IGES are in their own units.
  STL, OBJ, PLY and OFF have no units and are read as millimetres. 3MF is read
  as millimetres (its default). GLB is metres by the glTF standard and is
  converted to millimetres. A file with several bodies becomes one mesh and one
  program. For .gltf with separate .bin files, export a single .glb instead.
  Native CAD files (.f3d, .sldprt, ...) aren't accepted: export STEP.

TIMING AND LIMITS
  About 30 s per part when the service is warm, about 2 minutes after it has
  been idle (the model has to load). Jobs run one at a time, so yours may queue
  behind others. Each key has a daily job limit (default 50, resets 00:00 UTC);
  --check shows what's left.

READING THE RESULT
  The program is plain CadQuery: running it leaves the solid in `result`, in
  the same position and millimetre units as your input. It is a reconstruction,
  not your original model, so check the report:

    hausdorff_mm        max distance between the program's solid and your input.
                        Under ~0.5 mm: close match. Over ~1 mm: features may be
                        missing or wrong; small holes are the usual case.
    mean_deviation_mm   average distance; small even when one feature is missing
    volume_mm3          vs original_volume_mm3
    bbox_mm             size of the reconstructed solid
    steps_converted / steps_total
                        less than total means trailing steps failed and were
                        dropped; `warnings` says so
    cadena_iou          CADENA's volume overlap score; it can be high while a
                        hole is missing, so prefer hausdorff_mm

TESTING
  Use these while setting up or wiring the client into other code. Both return
  in about a second, use no GPU, and don't count toward the daily limit.

    python cadena_client.py --check             key valid? jobs left today?
    python cadena_client.py part.stl --test     uploads and validates part.stl, then
                                                returns a canned result (an 80 x 50 mm
                                                plate with 4 holes), marked as a test.
                                                Your file is NOT converted.

PYTHON
  The same functions, for use from code. The key defaults to CADENA_API_KEY;
  pass api_key="..." only if your program gets it from elsewhere (never
  hard-code it).

    from cadena_client import convert, check_key, submit, status, wait, ConversionError

    check_key()                    # {"name", "daily_limit", "used_today", "remaining_today"}

    result = convert("part.stl")   # upload, wait, return the result dict
    result["cadquery_mm_py"]       # the program, as a string
    result["report"]               # the fields under READING THE RESULT
    result["cadena_program_py"]    # CADENA's raw program (normalized units; for debugging)
    result["cadena_iou"], result["cadena_stop_reason"]

    convert("part.stl", test=True) # canned result, no conversion

    # Without blocking:
    job_id = submit("part.step")   # returns at once
    status(job_id)                 # {"status": queued|running|done|failed, "stage", "error", "result"?}
    result = wait(job_id)          # poll until done

    try:
        convert("part.stl")
    except ConversionError as e:   # bad key, rejected file, limit reached, job failed
        print(e)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

DEFAULT_URL = "https://gcx-15701--cadena-api.us-east.modal.run"
SUFFIXES = {".step", ".stp", ".iges", ".igs", ".stl", ".obj", ".ply", ".off", ".glb", ".3mf"}
KEY_ENV = "CADENA_API_KEY"


class ConversionError(Exception):
    """The service rejected the request or the conversion failed."""


def _key(api_key: str | None) -> str:
    key = api_key or os.environ.get(KEY_ENV, "").strip()
    if not key:
        raise ConversionError(f"no API key: set the {KEY_ENV} environment variable")
    return key


def _request(method: str, url: str, api_key: str | None, body: bytes | None = None, content_type: str | None = None) -> dict:
    headers = {"X-API-Key": _key(api_key), "Accept": "application/json"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read()).get("detail", "")
        except Exception:
            detail = ""
        raise ConversionError(f"HTTP {e.code}: {detail or e.reason}") from None


def check_key(api_key: str | None = None, url: str = DEFAULT_URL) -> dict:
    """Validate the key without running anything: name, daily_limit, used_today, remaining_today."""
    return _request("GET", f"{url}/whoami", api_key)


def submit(mesh_path: str | Path, api_key: str | None = None, url: str = DEFAULT_URL, test: bool = False) -> str:
    """Upload one file and return the job ID without waiting.

    test=True runs the same flow but returns a canned result (the 80x50 mm plate
    example) at once: the file is validated, not converted, and no GPU runs.
    """
    path = Path(mesh_path)
    if path.suffix.lower() not in SUFFIXES:
        raise ConversionError(f"{path.name}: unsupported type; use one of {' '.join(sorted(SUFFIXES))}")
    boundary = uuid.uuid4().hex
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    job = _request("POST", f"{url}/jobs" + ("?test=true" if test else ""), api_key, body, f"multipart/form-data; boundary={boundary}")
    return job["job_id"]


def status(job_id: str, api_key: str | None = None, url: str = DEFAULT_URL) -> dict:
    """Current job record: status, stage, error, and result when done."""
    return _request("GET", f"{url}/jobs/{job_id}", api_key)


def wait(job_id: str, api_key: str | None = None, url: str = DEFAULT_URL, timeout: float = 1800, verbose: bool = False) -> dict:
    """Poll until the job finishes. Returns the result; raises ConversionError on failure."""
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        job = status(job_id, api_key, url)
        if verbose and job.get("stage") != last:
            last = job.get("stage")
            print(f"[cadena] {job['status']}: {last}", file=sys.stderr, flush=True)
        if job["status"] == "done":
            return job["result"]
        if job["status"] == "failed":
            raise ConversionError(f"job {job_id} failed at {job.get('stage')}: {job.get('error')}")
        time.sleep(5)
    raise ConversionError(f"job {job_id} still running after {timeout:.0f} s; check later with status()")


def convert(mesh_path: str | Path, api_key: str | None = None, url: str = DEFAULT_URL, timeout: float = 1800,
            verbose: bool = False, test: bool = False) -> dict:
    """Upload, wait, and return the result. The key defaults to $CADENA_API_KEY.

    Keys in the result: cadquery_mm_py (the program), cadena_program_py (raw DSL),
    cadena_iou, cadena_stop_reason, report (volume, bbox, hausdorff_mm,
    mean_deviation_mm, steps_converted, steps_total, warnings).
    """
    job_id = submit(mesh_path, api_key, url, test)
    if verbose:
        print(f"[cadena] job {job_id}", file=sys.stderr, flush=True)
    return wait(job_id, api_key, url, timeout, verbose)


def main() -> int:
    p = argparse.ArgumentParser(
        description="Convert a CAD or mesh file to CadQuery (mm). Reads the API key from $CADENA_API_KEY.",
        epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mesh", nargs="?", help="CAD or mesh file: .step .stp .iges .igs .stl .obj .ply .off .glb .3mf")
    p.add_argument("--check", action="store_true", help="only check the API key and today's remaining jobs")
    p.add_argument("--test", action="store_true",
                   help="full job flow with a canned result: nothing converted, no GPU, not counted")
    p.add_argument("-o", "--output", help="output .py path (default: <input>_cadquery.py)")
    p.add_argument("--json", help="also write the full result (report, raw DSL) to this path")
    p.add_argument("--timeout", type=float, default=1800, help="seconds to wait (default 1800)")
    a = p.parse_args()

    if a.check:
        try:
            info = check_key()
        except ConversionError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(f"key ok: {info['name']}, {info['remaining_today']} of {info['daily_limit']} jobs left today (UTC)")
        return 0
    if not a.mesh:
        p.error("give a mesh file, or --check")

    mesh = Path(a.mesh)
    try:
        result = convert(mesh, timeout=a.timeout, verbose=True, test=a.test)
    except (ConversionError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    if a.test:
        print("TEST JOB: canned result (plate example), your file was not converted")
    out = Path(a.output) if a.output else mesh.with_name(f"{mesh.stem}_cadquery.py")
    out.write_text(result["cadquery_mm_py"])
    if a.json:
        Path(a.json).write_text(json.dumps(result, indent=2))
    rep = result["report"]
    print(f"wrote {out}")
    print(f"max deviation {rep['hausdorff_mm']} mm, mean {rep['mean_deviation_mm']} mm, "
          f"volume {rep['volume_mm3']} mm³ (input {rep['original_volume_mm3']}), "
          f"steps {rep['steps_converted']}/{rep['steps_total']}")
    for w in rep.get("warnings", []):
        print(f"warning: {w}")
    if rep["hausdorff_mm"] > 1.0:
        print("warning: max deviation over 1 mm; small features such as holes may be missing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
