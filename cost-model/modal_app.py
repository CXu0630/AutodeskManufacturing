"""Cost-model training on Modal: FabriCAD upload, graph building (CPU), training (GPU).

From the repo root, with .venv:

    modal run cost-model/modal_app.py::upload --src cost-model/data/FabriCAD/data/preview --release preview
    modal run cost-model/modal_app.py::preprocess --release preview
    modal run cost-model/modal_app.py::fit --release preview --run preview-v1 [--args "--epochs 300"]
    modal volume get cost-model-data runs/preview-v1 cost-model/runs/

Volume `cost-model-data`: raw/<release>/<sample>/ (CSVs + STEP), graphs/<release>/*.pkl, runs/<run>/.
"""

from __future__ import annotations

import shlex
from pathlib import Path

import modal

APP_NAME = "cost-model"
DATA = "/data"
SRC = Path(__file__).parent
CODE = ["fabricad.py", "approach.py", "estimate.py", "pricing.py", "vocab.py", "dataset.py", "model.py",
        "train.py"]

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
