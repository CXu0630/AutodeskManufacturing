"""cost_client.py: operations and price for a CNC part, from our hosted cost model.

A single file with no dependencies for STEP input: copy it anywhere and run it with
Python 3.9 or newer. CadQuery scripts (.py) are exported to STEP on your machine
first, so that needs `cadquery` installed locally; your script never leaves it.

SETUP
  It uses the same API key as the conversion client (starts with cdn_), read ONLY
  from the CADENA_API_KEY environment variable. See cadena_client.py for setting it
  without it appearing in your shell history. Then:

    python cost_client.py --check

COMMAND LINE
  python cost_client.py PART --material MATERIAL [--model rule|learned|RUN] [--threads 10,10]
                        [--stock LxWxH] [--shop SHOP.yaml] [--counts decoded|head] [--quote QTY]
                        [--out RESULT.json]

    PART          a STEP file (.step/.stp), or a CadQuery script that assigns the part to
                  `result` or `part` (exported locally)
    --material    a shop profile material name, or an alias: steel, aluminium
    --model       rule (default): geometry rules, the production default
                  learned: the trained B-rep model (run shown by --check)
                  RUN: a named training run, for comparisons
    --threads     nominal sizes of the threaded holes, e.g. 10,10,8
    --stock       box stock in mm, centred on the part (default: its bounding box)
    --shop        your shop profile (shops/*.yaml, schema shop_profile/1); default shops/fabricad.yaml
    --counts      learned models: counts from decoded faces (default) or the count head
    --quote QTY   also return a shop quote for a job of QTY parts (`quote` in the result)

  Prints the JSON result. Exit code 0 on success, 1 on any error.

RESULT
  steps[]           per process (milling, drilling): features, clamps, directions,
                    time_min, cost, cost_usd, breakdown (personnel / machine)
  total_cost, total_cost_usd, total_time_min, currency
  features[]        learned models: type, process, direction, face_ids (indices into
                    the part's Shape.Faces() order). The rule model gives `centroid` instead
  rule_baseline     learned models: the rule estimator's counts and cost for the same part
  assumptions[]     what was assumed (stock, cutting time, ...)
  not_priced[]      work the price leaves out (undercuts, turned parts, floor price)
  excludes[]        what the FabriCAD-convention price never includes (programming, material, ...)
  quote             with --quote: per_piece, job_total (and _usd), per_job (programming, setup),
                    per_piece_breakdown (machining, loading, deburring, material), times_min, excludes

LIMITS
  STEP up to 50 MB. Each key has a daily prediction limit (its conversion limit, counted
  separately; resets 00:00 UTC). A few seconds per part when warm, up to a minute cold.

PYTHON
    from cost_client import predict_cost, check_key, CostError
    res = predict_cost("part.step", "aluminium", model="learned", threads_mm=[8, 8])
    res["total_cost_usd"], res["steps"]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

DEFAULT_URL = "https://gcx-15701--cost-api.us-east.modal.run"
KEY_ENV = "CADENA_API_KEY"

_RUNNER = """
import sys, cadquery as cq
ns = {"__name__": "__cadquery__"}
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), ns)
r = ns.get("result", ns.get("part"))
if r is None:
    sys.exit("script must assign the part to `result` or `part`")
cq.exporters.export(r, sys.argv[2])
"""


class CostError(Exception):
    """The service rejected the request or the prediction failed."""


def _request(method: str, url: str, api_key: str | None, body: bytes | None = None,
             content_type: str | None = None) -> dict:
    key = api_key or os.environ.get(KEY_ENV, "").strip()
    if not key:
        raise CostError(f"no API key: set the {KEY_ENV} environment variable")
    headers = {"X-API-Key": key, "Accept": "application/json"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read()).get("detail", "")
        except Exception:
            detail = ""
        raise CostError(f"HTTP {e.code}: {detail or e.reason}") from None


def check_key(api_key: str | None = None, url: str = DEFAULT_URL) -> dict:
    """name, daily_limit, used_today, remaining_today, learned_run."""
    return _request("GET", f"{url}/whoami", api_key)


def _step_bytes(path: Path, timeout: int = 120) -> bytes:
    if path.suffix.lower() in (".step", ".stp"):
        return path.read_bytes()
    if path.suffix.lower() != ".py":
        raise CostError(f"{path.name}: give a STEP file or a CadQuery script (.py)")
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "part.step"
        r = subprocess.run([sys.executable, "-c", _RUNNER, str(path), str(out)],
                           capture_output=True, text=True, timeout=timeout)
        if r.returncode or not out.exists():
            raise CostError(f"CadQuery script failed (is cadquery installed?):\n{r.stderr[-2000:]}")
        return out.read_bytes()


def predict_cost(part: str | Path, material: str, model: str = "rule", threads_mm: list[float] | None = None,
                 stock_mm: str | None = None, shop: str | Path | None = None, counts: str = "decoded",
                 quantity: int | None = None, api_key: str | None = None, url: str = DEFAULT_URL) -> dict:
    """Operations and price for one part (STEP file or CadQuery script). The key defaults to $CADENA_API_KEY."""
    path = Path(part)
    fields = {"material": material, "model": model, "counts": counts,
              "threads_mm": ",".join(str(t) for t in threads_mm or []), "stock_mm": stock_mm or "",
              "shop": Path(shop).read_text() if shop else "", "quantity": quantity or ""}
    b = uuid.uuid4().hex
    body = b"".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                    for k, v in fields.items())
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.stem}.step\"\r\n"
             f"Content-Type: application/octet-stream\r\n\r\n").encode() + _step_bytes(path) + f"\r\n--{b}--\r\n".encode()
    return _request("POST", f"{url}/predict", api_key, body, f"multipart/form-data; boundary={b}")


def main() -> int:
    p = argparse.ArgumentParser(description="Operations and price for a CNC part. Reads the API key from $CADENA_API_KEY.",
                                epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("part", nargs="?", help="STEP file or CadQuery script")
    p.add_argument("--check", action="store_true", help="only check the key and today's remaining predictions")
    p.add_argument("--material")
    p.add_argument("--model", default="rule", help="rule | learned | a training run name")
    p.add_argument("--threads", default="", help="threaded hole sizes, e.g. 10,10,8")
    p.add_argument("--stock", help="box stock LxWxH in mm")
    p.add_argument("--shop", help="shop profile YAML")
    p.add_argument("--counts", choices=("decoded", "head"), default="decoded")
    p.add_argument("--quote", type=int, metavar="QTY", help="also quote a job of QTY parts")
    p.add_argument("--out", help="also write the JSON here")
    a = p.parse_args()
    try:
        if a.check:
            info = check_key()
            print(f"key ok: {info['name']}, {info['remaining_today']} of {info['daily_limit']} predictions left "
                  f"today (UTC); learned model: {info['learned_run']}")
            return 0
        if not a.part or not a.material:
            p.error("give a part and --material, or --check")
        res = predict_cost(a.part, a.material, a.model, [float(x) for x in a.threads.split(",") if x],
                           a.stock, a.shop, a.counts, a.quote)
    except (CostError, OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    text = json.dumps(res, indent=2, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
