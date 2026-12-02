"""HTTP API over the Manu-Sense backend. The React app (../web) talks only to this.

Run (development):   uvicorn api:app --reload --port 8000
Run (demo):          python api.py      # also serves the built React app from ../web/dist

The API is stateless: the browser sends code, shop profile, intents and verdicts
with each call. The pipeline (validator, designer agent, cost model) lives in backend/, not here.
"""
from __future__ import annotations

import hashlib
import os
from collections import Counter
from functools import lru_cache

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend import checks, convert, cost, designer, keys, llm_usage, stub, topology
from backend.intent import taxonomy
from backend.samples import SAMPLES
from backend.shop import new_shop

app = FastAPI(title="Manu-Sense API", version="0.2")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


def _plain(err: Exception) -> str:
    """An agent error for the user: a rejected key in one sentence instead of the SDK's text (which also echoes
    part of the key)."""
    msg = str(err)
    if "credentials rejected" in msg or "401" in msg and "API key" in msg:
        return 'The AI provider rejected your API key: check it under "API keys" in the top bar.'
    return msg


def _keys(fn, headers):
    """keys.llm or keys.cadena on a request's headers; 400 (without the key) when a header can't be a key."""
    try:
        return fn(headers)
    except keys.KeyError_ as e:
        raise HTTPException(400, str(e)) from None


@lru_cache(maxsize=64)
def _part(code: str):
    return stub.load_part(code)


@lru_cache(maxsize=32)
def _mesh(code: str):
    part = _part(code)
    return topology.mesh_payload(part) if part.status == "ok" else None


def _analyze(body: dict, code: str | None = None, review: bool = False, usage: dict | None = None,
             llm: dict | None = None) -> dict:
    code = code if code is not None else body.get("code", "")
    return stub.analyze(code, _part(code), body.get("shop") or new_shop(), None,
                        body.get("verdicts") or {}, body.get("intents") or [], body.get("material"), review, usage,
                        int(body.get("quantity") or 1), body.get("envelope"), llm)


def _metered(endpoint: str, body: dict, card_ids: list[str], run):
    """Run one LLM generation, run(usage dict) -> result. Returns (result, usage block) and logs a CSV row,
    also when the generation fails after making API calls (it was still paid for)."""
    raw: dict = {}
    code = body.get("code", "")
    request_id = "gui-" + hashlib.sha1(code.encode()).hexdigest()[:12]   # the validator's and designer's id

    def record(outcome: str) -> dict | None:
        usage = llm_usage.block(raw)
        if usage:
            llm_usage.log(endpoint, body.get("part") or "", request_id, card_ids, usage, outcome)
        return usage

    try:
        out = run(raw)
    except Exception:
        record("error")
        raise
    return out, record("ok")


def _version(body: dict) -> tuple:
    """(code, shop, material, quantity) as analyze uses them: one version of the part, for checks.reviewed."""
    return (body.get("code", ""), body.get("shop") or new_shop(), body.get("material") or stub.DEFAULT_MATERIAL,
            int(body.get("quantity") or 1))


def _review_needed(body: dict) -> dict:
    """This version's validator-agent review (checks.reviewed); 409 when there is none. The pipeline is always
    review, then fix: the designer works only from a review."""
    rv = checks.reviewed(*_version(body))
    if not rv:
        raise HTTPException(409, "Review the part with the validator agent first: the designer agent fixes from its review.")
    return rv


# Findings that mean "can't be made as drawn": whole-part (PART-), the shop's tools (TOOL-), an undercut (U-01).
CANT_MAKE = ("PART-", "TOOL-", "U-01")


def _cant_make(report: dict) -> Counter:
    """How many can't-make findings a report has, per kind: cards, and the quote's not-priced items by their first
    words ("undercut at …", "no end mill …")."""
    n = Counter(i["check"] for i in report.get("issues", []) if i["check"].startswith(CANT_MAKE))
    q = ((report.get("summary") or {}).get("quote") or {})
    n.update(" ".join(x.split()[:2]) for x in q.get("not_priced") or [])
    return n


def _guard(body: dict, new_code: str) -> None:
    """Reject an agent change that makes the part harder or impossible to make: a new can't-make finding on the new
    code that the current code doesn't have (round 3: a taper that made a dovetail, corners below the smallest
    cutter). The change isn't applied; the run was still paid."""
    before, after = _cant_make(_analyze(body)), _cant_make(_analyze(body, new_code))
    worse = sorted(k for k in after if after[k] > before.get(k, 0))
    if worse:
        raise HTTPException(502, "The agent's change was not applied: it would make the part harder or impossible to make "
                                 f"({', '.join(worse)}). Fix this card by hand, or ask the shop.")


def _propose(body: dict, endpoint: str, card_ids: list[str], issue_ids: list[str] | None, llm: dict,
             review: dict) -> dict:
    """The designer agent's change (slow, paid: an LLM session) from the validator agent's review of this version,
    plus its usage block. 502 with the reason when there is none."""
    code, shop, material, _ = _version(body)
    try:
        out, usage = _metered(endpoint, body, card_ids, lambda raw: designer.propose(
            code, shop, material, designer.notes(body.get("intents"), body.get("brief")), issue_ids, usage=raw,
            llm=llm, review=review))
    except designer.FixError as e:
        raise HTTPException(502, _plain(e)) from e
    if out["code"] != code:
        _guard(body, out["code"])
    return {**out, "usage": usage}


# ------------------------------------------------------------------ reference data
@app.get("/api/samples")
def samples():
    return [{"key": k, "label": v["label"], "code": v["code"]} for k, v in SAMPLES.items()]


@app.get("/api/taxonomy")
def get_taxonomy():
    return taxonomy()


@app.get("/api/shops")
def shops():
    """Shop profiles in ../shops/ and the auto-select choices, for the Machinist screen."""
    return checks.profiles()


@app.get("/api/shop/default")
def default_shop():
    return new_shop()


@app.get("/api/shop/defaults")
def shop_defaults():
    """What an unset Machinist field means: the ruleset's limits and the cost profile's rates (USD)."""
    return {"limits": checks.limits(), "pricing": cost.defaults(), "materials": cost.MATERIALS}


# ------------------------------------------------------------------ file upload
@app.post("/api/convert")
def convert_start(request: Request, body: dict = Body(...)):
    """Start converting an uploaded CAD or mesh file ({name, data: base64}) to CadQuery: {job_id}."""
    key = _keys(keys.cadena, request.headers)
    try:
        return {"job_id": convert.start(body.get("name") or "", body.get("data") or "", key)}
    except convert.ConvertError as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/convert/{job_id}")
def convert_status(job_id: str, request: Request):
    """{status: queued|running|done|failed, stage, error, code, report}."""
    key = _keys(keys.cadena, request.headers)
    try:
        return convert.poll(job_id, key)
    except convert.ConvertError as e:
        raise HTTPException(502, str(e)) from e


# ------------------------------------------------------------------ pipeline
@app.post("/api/build")
def build(body: dict = Body(...)):
    """Run the CadQuery code; return pickable geometry and re-matched intent targets."""
    code = body.get("code", "")
    part = _part(code)
    if part.status != "ok":
        return {"status": "error", "message": part.message}
    mesh = _mesh(code)
    return {"status": "ok", "mesh": mesh, "matches": topology.match_targets(body.get("intents") or [], mesh)}


@app.post("/api/analyze")
def analyze(body: dict = Body(...)):
    """Issue report for the current code, plus rev A for before/after."""
    out = {"report": _analyze(body)}
    base = body.get("base_code")
    if base and base != body.get("code"):
        out["base_report"] = _analyze(body, base)
    return out


@app.post("/api/review")
def review(request: Request, body: dict = Body(...)):
    """Analyze plus the validator's LLM review on the user's provider and key: {report, usage}. Slow, paid;
    on demand."""
    from cnc_dfm_review import ReviewError

    llm = _keys(keys.llm, request.headers)
    try:
        report, usage = _metered("review", body, [], lambda raw: _analyze(body, review=True, usage=raw, llm=llm))
        return {"report": report, "usage": usage}
    except ReviewError as e:
        raise HTTPException(502, f"Validator review failed: {_plain(e)}") from e


@app.post("/api/fix_costs")
def fix_costs(body: dict = Body(...)):
    """Each fix's change to the unit cost, {issue id: USD or null}. Slow; the UI calls it after /api/analyze."""
    code = body.get("code", "")
    return {"impacts": stub.fix_costs(code, _analyze(body), body.get("material") or stub.DEFAULT_MATERIAL)}


@app.post("/api/fix")
def fix(request: Request, body: dict = Body(...)):
    """The designer agent's change for one issue card, from the validator agent's review: {code, proposal, usage}.
    409 if this version hasn't been reviewed."""
    llm = _keys(keys.llm, request.headers)
    review = _review_needed(body)
    iss = next((i for i in _analyze(body)["issues"] if i["id"] == body.get("issue_id")), None)
    if not iss:
        raise HTTPException(404, "Issue not found")
    if not iss["rule_issue_ids"]:
        raise HTTPException(400, "The agent fixes rule findings; this card (a whole-part problem or the shop's tools) needs a change by hand.")
    return _propose(body, "fix", [iss["id"]], iss["rule_issue_ids"], llm, review)


@app.post("/api/fix_all")
def fix_all(request: Request, body: dict = Body(...)):
    """The designer agent's change for every open issue the shop hasn't accepted, from the validator agent's review:
    {code, applied, proposal, usage}. 409 if this version hasn't been reviewed.
    One proposal answers the whole brief (fixes interact); the UI re-analyzes the new code."""
    llm = _keys(keys.llm, request.headers)
    review = _review_needed(body)
    todo = [i for i in _analyze(body)["issues"] if i.get("shop_verdict") != "handle" and i["rule_issue_ids"]]
    if not todo:
        return {"code": body.get("code", ""), "applied": [], "proposal": None, "usage": None}
    out = _propose(body, "fix_all", [i["id"] for i in todo], [x for i in todo for x in i["rule_issue_ids"]],
                   llm, review)
    edit = (out["proposal"].get("code_edit") or {}).get("issue_ids", [])
    done = set(edit) | {x for c in out["proposal"]["changes"] for x in c["issue_ids"]}
    return {**out, "applied": [i["check"] for i in todo if done & set(i["rule_issue_ids"])]}


# ------------------------------------------------------------------ built React app
DIST = os.path.join(os.path.dirname(__file__), "..", "web", "dist")
if os.path.isdir(DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = os.path.join(DIST, path)
        return FileResponse(f if path and os.path.isfile(f) else os.path.join(DIST, "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
