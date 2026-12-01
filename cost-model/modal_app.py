"""Cost model on Modal: FabriCAD upload, graph building (CPU), training (GPU), and the prediction API.

From the repo root, with .venv:

    modal run cost-model/modal_app.py::upload --src cost-model/data/FabriCAD/data/preview --release preview
    modal run cost-model/modal_app.py::preprocess --release preview
    modal run cost-model/modal_app.py::fit --release preview --run preview-v1 [--args "--epochs 300"]
    modal volume get cost-model-data runs/preview-v1 cost-model/runs/

    modal deploy cost-model/modal_app.py      # serves POST /predict at the `cost-api` URL (cost_client.py)

Volume `cost-model-data`: raw/<release>/<sample>/ (CSVs + STEP), graphs/<release>/*.pkl, runs/<run>/.
The API uses the conversion service's keys (`cadena-api-keys`, issued with cadena-cadquery-conversion/keys.py).
"""

import shlex
from pathlib import Path

import modal

APP_NAME = "cost-model"
DATA = "/data"
SRC = Path(__file__).parent
CODE = ["fabricad.py", "approach.py", "estimate.py", "pricing.py", "vocab.py", "dataset.py", "model.py",
        "train.py", "predict.py"]
LEARNED_RUN = "synth-v5-3k"  # checkpoint behind model="learned": runs/<run>/best.pt on the volume
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
DEFAULT_DAILY_LIMIT = 50  # as the conversion service: used when a key has no daily_limit

vol = modal.Volume.from_name("cost-model-data", create_if_missing=True)


def _with_code(image: modal.Image) -> modal.Image:
    for f in CODE:
        image = image.add_local_file(SRC / f, f"/opt/cost/{f}")
    # pricing finds the shop profile at ../shops/ and the validator's contracts at ../validator/src/
    # (contracts then finds the schemas at ../validator/schemas/), mirroring the repo layout
    repo = SRC.parent
    image = image.add_local_file(repo / "shops" / "fabricad.yaml", "/opt/shops/fabricad.yaml")
    for f in ("__init__.py", "contracts.py"):
        image = image.add_local_file(repo / "validator" / "src" / "cnc_dfm" / f, f"/opt/validator/src/cnc_dfm/{f}")
    return image.add_local_dir(repo / "validator" / "schemas", "/opt/validator/schemas")


cad_image = _with_code(
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libgl1", "libglu1-mesa", "libxrender1", "libxext6")
    .pip_install("cadquery==2.5.2", "cadquery-ocp==7.7.2", "numpy==2.2.6", "jsonschema==4.26.0", "pyyaml==6.0.4")
    .env({"PYTHONPATH": "/opt/cost"})
)
train_image = _with_code(
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("torch==2.5.1", "numpy==2.2.6", "jsonschema==4.26.0", "pyyaml==6.0.4")
    .env({"PYTHONPATH": "/opt/cost"})
)

serve_image = _with_code(
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libgl1", "libglu1-mesa", "libxrender1", "libxext6")
    .pip_install("cadquery==2.5.2", "cadquery-ocp==7.7.2", "numpy==2.2.6", "jsonschema==4.26.0", "pyyaml==6.0.4",
                 "fastapi[standard]==0.115.6")
    .pip_install("torch==2.5.1", index_url="https://download.pytorch.org/whl/cpu")
    .env({"PYTHONPATH": "/opt/cost"})
)
# written only by cadena-cadquery-conversion/keys.py: one JSON per key, named by the key's SHA-256
keys_vol = modal.Volume.from_name("cadena-api-keys", create_if_missing=True)
usage = modal.Dict.from_name("cadena-api-usage", create_if_missing=True)

app = modal.App(APP_NAME)


@app.function(image=cad_image, volumes={DATA: vol}, cpu=1, memory=2048, timeout=900, max_containers=20)
def build_graphs(sample: str, release: str) -> list[str]:
    """One FabriCAD sample -> graphs/<release>/<sample>_<segment>.pkl."""
    import pickle

    from dataset import segment_graphs

    out = Path(DATA) / "graphs" / release
    out.mkdir(parents=True, exist_ok=True)
    graphs = segment_graphs(Path(DATA) / "raw" / release / sample)
    for g in graphs:
        (out / f"{g['id']}.pkl").write_bytes(pickle.dumps(g))
    vol.commit()
    return [g["id"] for g in graphs]


@app.function(image=train_image, volumes={DATA: vol}, gpu=["L4", "A10G"], cpu=4, memory=16384,
              timeout=4 * 3600, max_containers=1)  # one GPU at a time: shared $30/month workspace
def train(release: str, run: str, args: list[str]) -> dict:
    import train as trainer

    vol.reload()
    summary = trainer.main(["--data", f"{DATA}/graphs/{release}", "--out", f"{DATA}/runs/{run}", *args])
    vol.commit()
    return summary


# One request per container: OCC isn't thread-safe. CPU only; a prediction takes a few seconds.
@app.function(image=serve_image, volumes={DATA: vol}, cpu=2, memory=4096, timeout=300, max_containers=2,
              scaledown_window=300)
@modal.asgi_app(label="cost-api")
def web():
    import datetime
    import hashlib
    import json
    import re
    import tempfile
    import time

    from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile

    api = FastAPI(title="Cost model", version="1",
                  description="One STEP part in, operations and price out. Send X-API-Key on every request.")
    key_cache: dict[str, tuple[float, dict | None]] = {}

    def lookup_key(h: str) -> dict | None:  # same rules as the conversion endpoint
        hit = key_cache.get(h)
        if hit and time.time() - hit[0] < 30:  # revocations take effect within 30 s
            return hit[1]
        try:
            rec = json.loads(b"".join(keys_vol.read_file(f"{h}.json")))
        except Exception:
            rec = None
        key_cache[h] = (time.time(), rec)
        return rec

    def auth(x_api_key: str | None = Header(None), authorization: str | None = Header(None)) -> dict:
        key = x_api_key
        if not key and authorization and authorization.lower().startswith("bearer "):
            key = authorization[7:].strip()
        if not key:
            raise HTTPException(401, "missing API key (X-API-Key header)")
        h = hashlib.sha256(key.encode()).hexdigest()
        rec = lookup_key(h)
        if not rec or rec.get("revoked"):
            raise HTTPException(401, "invalid or revoked API key")
        return {"hash": h, **rec}

    def counter(who: dict) -> str:  # own daily count, separate from conversion jobs; resets 00:00 UTC
        return f"cost:{who['hash']}:{datetime.datetime.now(datetime.timezone.utc).date().isoformat()}"

    @api.get("/health")
    def health():
        return {"ok": True}

    @api.get("/whoami")
    def whoami(who: dict = Depends(auth)):
        limit, used = who.get("daily_limit", DEFAULT_DAILY_LIMIT), usage.get(counter(who), 0)
        return {"name": who.get("name"), "daily_limit": limit, "used_today": used,
                "remaining_today": max(limit - used, 0), "learned_run": LEARNED_RUN}

    @api.post("/predict")
    def predict_part(file: UploadFile = File(...), material: str = Form(...), model: str = Form("rule"),
                     threads_mm: str = Form(""), stock_mm: str = Form(""), counts: str = Form("decoded"),
                     shop: str = Form(""), quantity: str = Form(""), who: dict = Depends(auth)):
        import cadquery as cq

        from pricing import load_shop
        from predict import add_usd, box_stock, predict

        if Path(file.filename or "").suffix.lower() not in (".step", ".stp"):
            raise HTTPException(415, "upload one STEP file (.step/.stp); cost_client.py exports CadQuery scripts")
        if model == "learned":
            model = LEARNED_RUN
        if model != "rule":
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", model) or not (Path(DATA) / "runs" / model / "best.pt").is_file():
                raise HTTPException(400, f"model: 'rule', 'learned' or a run on the volume (no run {model!r})")
            model = str(Path(DATA) / "runs" / model / "best.pt")
        if counts not in ("decoded", "head"):
            raise HTTPException(400, "counts: 'decoded' or 'head'")
        try:
            threads = [float(x) for x in threads_mm.split(",") if x.strip()]
            qty = int(quantity) if quantity.strip() else None
            if qty is not None and not 1 <= qty <= 100000:
                raise ValueError("quantity: 1 to 100000")
            if stock_mm and not re.fullmatch(r"[0-9.]+x[0-9.]+x[0-9.]+", stock_mm):
                raise ValueError("stock_mm: LxWxH in mm")
        except ValueError as e:
            raise HTTPException(400, str(e))
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if not data:
            raise HTTPException(400, "empty file")
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"file over {MAX_UPLOAD_BYTES // 2**20} MB")

        with tempfile.TemporaryDirectory() as d:
            step = Path(d) / "part.step"
            step.write_bytes(data)
            try:
                if shop:  # the caller's shop profile (YAML or JSON), checked against shop_profile/1
                    (Path(d) / "shop.yaml").write_text(shop)
                prof = load_shop(Path(d) / "shop.yaml" if shop else None)
            except Exception as e:
                raise HTTPException(400, f"shop profile: {e}"[:2000])
            try:
                part = cq.importers.importStep(str(step)).val()
            except Exception as e:
                raise HTTPException(400, f"could not read the STEP file: {e}"[:1000])
            c = counter(who)  # counted once the inputs are readable
            used = usage.get(c, 0)
            if used >= who.get("daily_limit", DEFAULT_DAILY_LIMIT):
                raise HTTPException(429, "daily prediction limit reached for this key")
            usage[c] = used + 1
            try:
                res = predict(part, material, model, box_stock(part, stock_mm) if stock_mm else None, prof,
                              threads, counts, qty)
            except (KeyError, ValueError) as e:  # unknown material, bad stock, ...
                raise HTTPException(400, f"{type(e).__name__}: {e}"[:2000])
        res = add_usd(res, prof["costing"]["usd_rate"])
        if res["model"].get("path"):
            res["model"]["path"] = Path(res["model"]["path"]).parent.name  # run name, not the container path
        return {"input": (file.filename or "")[:200], **res}

    return api


@app.local_entrypoint()
def upload(src: str, release: str = "preview"):
    """Copy FabriCAD samples (CSVs and STEP only, no renders) to raw/<release>/."""
    root = Path(src)
    n = 0
    with vol.batch_upload(force=True) as batch:
        for f in sorted(root.rglob("*")):
            if f.is_file() and f.suffix.lower() in (".csv", ".step"):
                batch.put_file(f, f"/raw/{release}/{f.relative_to(root).as_posix()}")
                n += 1
    print(f"uploaded {n} files to raw/{release}")


@app.local_entrypoint()
def preprocess(release: str = "preview"):
    samples = sorted(e.path.rsplit("/", 1)[-1] for e in vol.listdir(f"/raw/{release}"))
    ids = [i for r in build_graphs.map(samples, kwargs={"release": release}, return_exceptions=True)
           if not isinstance(r, Exception) for i in r]
    print(f"{len(samples)} samples -> {len(ids)} graphs in graphs/{release}")


@app.local_entrypoint()
def fit(release: str = "preview", run: str = "preview", args: str = ""):
    summary = train.remote(release, run, shlex.split(args))
    print(summary["final"])
    print(f"checkpoints: modal volume get cost-model-data runs/{run} cost-model/runs/")
