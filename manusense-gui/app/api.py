"""HTTP API over the Manu-Sense backend. The React app (../web) talks only to this.

Run (development):   uvicorn api:app --reload --port 8000
Run (demo):          python api.py      # also serves the built React app from ../web/dist

The API is stateless: the browser sends code, shop profile, intents and verdicts
with each call. Swap the stub for the real analyzer inside backend/, not here.
"""
from __future__ import annotations

import os
from functools import lru_cache

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend import stub, topology
from backend.intent import taxonomy
from backend.samples import SAMPLES
from backend.shop import new_shop

app = FastAPI(title="Manu-Sense API", version="0.2")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


@lru_cache(maxsize=64)
def _part(code: str):
    return stub.load_part(code)


@lru_cache(maxsize=32)
def _mesh(code: str):
    part = _part(code)
    return topology.mesh_payload(part) if part.status == "ok" else None


def _analyze(body: dict, code: str | None = None) -> dict:
    code = code if code is not None else body.get("code", "")
    return stub.analyze(code, _part(code), body.get("shop") or new_shop(), None,
                        body.get("verdicts") or {}, body.get("intents") or [], body.get("material"))


# ------------------------------------------------------------------ reference data
@app.get("/api/samples")
def samples():
    return [{"key": k, "label": v["label"], "code": v["code"]} for k, v in SAMPLES.items()]


@app.get("/api/taxonomy")
def get_taxonomy():
    return taxonomy()


@app.get("/api/shop/default")
def default_shop():
    return new_shop()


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


@app.post("/api/fix_costs")
def fix_costs(body: dict = Body(...)):
    """Each fix's change to the unit cost, {issue id: USD or null}. Slow; the UI calls it after /api/analyze."""
    code = body.get("code", "")
    return {"impacts": stub.fix_costs(code, _analyze(body), body.get("material") or (body.get("shop") or new_shop())["material"])}


@app.post("/api/fix")
def fix(body: dict = Body(...)):
    """Apply one suggested fix (by issue id) and return the new code."""
    rep = _analyze(body)
    iss = next((i for i in rep["issues"] if i["id"] == body.get("issue_id")), None)
    if not iss:
        raise HTTPException(404, "Issue not found")
    if (iss.get("suggested_fix") or {}).get("blocked_by_intent"):
        raise HTTPException(409, "This fix conflicts with a locked design intent")
    return {"code": stub.apply_fix(body["code"], iss)}


@app.post("/api/fix_all")
def fix_all(body: dict = Body(...)):
    """Apply every allowed fix, re-checking after each one (fixes interact)."""
    code, applied = body.get("code", ""), []
    for _ in range(6):
        rep = _analyze(body, code)
        todo = [i for i in rep["issues"] if i.get("suggested_fix") and not i["suggested_fix"].get("blocked_by_intent")
                and i.get("shop_verdict") != "handle"]
        if not todo:
            break
        code = stub.apply_fix(code, todo[0])
        applied.append(todo[0]["check"])
    return {"code": code, "applied": applied}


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
