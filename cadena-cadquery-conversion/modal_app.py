"""Mesh/B-rep -> CadQuery conversion service on Modal, using CADENA-RL.

One file in, one CadQuery program (mm) out, behind API keys we issue. Design,
endpoints and pitfalls: docs/cadena-cadquery-conversion.md. From the repo root:

    modal run cadena-cadquery-conversion/modal_app.py::download_weights   # once per workspace
    modal deploy cadena-cadquery-conversion/modal_app.py                  # web API + job functions
    modal run cadena-cadquery-conversion/modal_app.py::formats_selftest   # input-format check, CPU only
"""

import hashlib
import json
import os
import shutil
import signal
import subprocess
import time
import uuid
from pathlib import Path

import modal

APP_NAME = "cadena-conversion"
CADENA_REPO = "https://github.com/zhemdi/cadena.git"
CADENA_COMMIT = "b636649d1c59e4a4b52f5b683af18d6b136b082b"  # reviewed 2026-11-18
HF_MODEL = "kulibinai/cadena"

WEIGHTS = "/weights"  # Volume: HF snapshot, checkpoint at /weights/rl
RUNS = "/runs"        # Volume: jobs/<id>/
CADENA = "/opt/cadena"

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
# B-rep (exact CAD) and mesh formats accepted. Everything is converted to one STL before CADENA sees it.
BREP_SUFFIXES = {".step", ".stp", ".iges", ".igs"}
MESH_SUFFIXES = {".stl", ".obj", ".ply", ".off", ".glb", ".3mf"}
INPUT_SUFFIXES = BREP_SUFFIXES | MESH_SUFFIXES
DEFAULT_DAILY_LIMIT = 50

weights_vol = modal.Volume.from_name("cadena-weights", create_if_missing=True)
runs_vol = modal.Volume.from_name("cadena-runs", create_if_missing=True)
# API keys: one JSON file per key, named by the key's SHA-256. Written only by keys.py.
# (A Volume, not a Dict: Dict entries expire after 7 days without reads or writes.)
keys_vol = modal.Volume.from_name("cadena-api-keys", create_if_missing=True)
usage = modal.Dict.from_name("cadena-api-usage", create_if_missing=True)  # daily counters only

# Pins follow CADENA's environment.yml.
image = (
    # Modal 2026.10 image builder needs 3.11+; CADENA itself pins 3.10.
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "curl", "libgl1", "libglu1-mesa", "libxrender1", "libxext6", "xvfb", "libosmesa6")
    .pip_install(
        "vllm==0.10.1.1",
        "torch==2.7.1",
        "transformers==4.56.0",
        "qwen-vl-utils==0.0.10",
        "openai==1.102.0",
        "cadquery==2.5.2",
        "cadquery-ocp==7.7.2",
        "trimesh==4.4.0",
        "manifold3d==3.5.0",
        "point-cloud-utils==0.34.0",
        "pykdtree==1.4.3",
        "numpy==2.2.6",
        "scipy==1.13.1",
        "pyvista==0.46.3",
        "vtk==9.5.2",
        "datasets==4.0.0",
        "pillow==10.4.0",
        "tqdm==4.67.1",
        "huggingface_hub",
    )
    .run_commands(
        f"git clone {CADENA_REPO} {CADENA}",
        f"cd {CADENA} && git checkout {CADENA_COMMIT}",
    )
    .pip_install("lxml==5.3.0", "networkx==3.4.2")  # trimesh 3MF read/write; own layer so vLLM's isn't rebuilt
    .env({"PYTHONPATH": CADENA, "PYVISTA_OFF_SCREEN": "true", "HF_HOME": f"{WEIGHTS}/hf-cache"})
    .add_local_file(Path(__file__).parent / "to_cadquery.py", "/opt/to_cadquery.py")
)

# The API front end never touches CAD code, so it gets a small image and starts fast.
web_image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("fastapi[standard]==0.115.6")
    # canned result for test jobs (POST /jobs?test=true): no geometry, no GPU
    .add_local_dir(Path(__file__).parent / "examples" / "00_plate_4_holes", "/opt/test_result")
)

app = modal.App(APP_NAME, image=image)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _run(cmd: list[str], log_path: Path, timeout: int, cwd: str | None = None, env: dict | None = None):
    """Run a subprocess in its own process group; kill the whole group on timeout."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w") as log:
        p = subprocess.Popen(cmd, cwd=cwd, env=env or dict(os.environ), stdout=log,
                             stderr=subprocess.STDOUT, start_new_session=True)
        try:
            rc = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            raise RuntimeError(f"{Path(cmd[1]).name} timed out after {timeout}s")
    if rc != 0:
        tail = log_path.read_text()[-1500:]
        raise RuntimeError(f"{Path(cmd[1]).name} exited with {rc}:\n{tail}")


def _to_stl(src: Path, dst: Path):
    """Convert one accepted input file to a single STL mesh in mm.

    STEP and IGES are tessellated with CadQuery/OpenCascade. Mesh formats are read
    with trimesh and merged into one mesh. STL, OBJ, PLY and OFF carry no units
    and are taken as mm; 3MF defaults to mm; GLB is metres by spec, so it is
    scaled by 1000.
    """
    import cadquery as cq
    import trimesh

    suffix = src.suffix.lower()
    dst.parent.mkdir(parents=True, exist_ok=True)
    if suffix in (".step", ".stp"):
        shape = cq.importers.importStep(str(src))
        if not shape.solids().size():
            raise ValueError("STEP file contains no solids")
        cq.exporters.export(shape, str(dst))
    elif suffix in (".iges", ".igs"):
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.IGESControl import IGESControl_Reader

        reader = IGESControl_Reader()
        if reader.ReadFile(str(src)) != IFSelect_RetDone:
            raise ValueError("could not read IGES file")
        reader.TransferRoots()
        shape = cq.Shape.cast(reader.OneShape())
        if not shape.Faces():
            raise ValueError("IGES file contains no surfaces")
        cq.exporters.export(cq.Workplane().add(shape), str(dst))
    elif suffix in MESH_SUFFIXES:
        mesh = trimesh.load(str(src), force="mesh")
        if suffix == ".glb":
            mesh.apply_scale(1000.0)
        if len(mesh.faces) == 0:
            raise ValueError("file contains no triangles")
        mesh.export(str(dst))
    else:
        raise ValueError(f"unsupported format {suffix}")
    check = trimesh.load(str(dst), force="mesh")
    if len(check.faces) == 0:
        raise ValueError("converted mesh has no faces")


def _key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


# ---------------------------------------------------------------------------
# setup and checks
# ---------------------------------------------------------------------------

@app.function(timeout=300, cpu=2)
def formats_selftest():
    """Write a 40x30x20 mm box (with a hole) in every accepted format and check each converts back to it."""
    import tempfile

    import cadquery as cq
    import trimesh
    from OCP.IGESControl import IGESControl_Writer

    part = cq.Workplane("XY").box(40, 30, 20).faces(">Z").workplane().hole(8)
    expected = part.val().Volume()
    d = Path(tempfile.mkdtemp())
    cq.exporters.export(part, str(d / "box.step"))
    w = IGESControl_Writer("MM", 1)  # 1 = B-rep solids
    w.AddShape(part.val().wrapped)
    w.ComputeModel()
    w.Write(str(d / "box.iges"))
    cq.exporters.export(part, str(d / "box.stl"))
    tm = trimesh.load(str(d / "box.stl"))
    for ext in ("obj", "ply", "off", "3mf"):
        tm.export(str(d / f"box.{ext}"))
    tm.copy().apply_scale(0.001).export(str(d / "box.glb"))  # glTF is metres
    results = {}
    for f in sorted(d.iterdir()):
        if f.suffix.lower() not in INPUT_SUFFIXES:
            continue
        try:
            _to_stl(f, d / "out" / f"{f.stem}{f.suffix}.stl")
            m = trimesh.load(str(d / "out" / f"{f.stem}{f.suffix}.stl"), force="mesh")
            err = abs(abs(m.volume) - expected) / expected
            results[f.suffix] = f"ok: volume error {err:.2%}, extents {[round(float(x), 2) for x in m.extents]}" \
                if err < 0.01 else f"FAIL: volume error {err:.2%}"
        except Exception as e:
            results[f.suffix] = f"FAIL: {type(e).__name__}: {e}"
    for k, v in results.items():
        print(f"{k:6} {v}")
    return results


@app.function(volumes={WEIGHTS: weights_vol}, timeout=3600, cpu=2)
def download_weights():
    from huggingface_hub import snapshot_download

    snapshot_download(HF_MODEL, allow_patterns=["rl/*"], local_dir=WEIGHTS)
    weights_vol.commit()
    for p in sorted(Path(WEIGHTS, "rl").iterdir()):
        print(p.name, p.stat().st_size)


# ---------------------------------------------------------------------------
# web jobs: one mesh in, one CadQuery program out
# ---------------------------------------------------------------------------

@app.cls(
    gpu=["L4", "A10G"],  # fall back to A10G when no L4 is free; both 24 GB
    cpu=4,
    memory=16384,
    timeout=1200,
    volumes={WEIGHTS: weights_vol, RUNS: runs_vol},
    max_containers=1,     # hard cost cap: one GPU at a time; extra jobs queue
    scaledown_window=300, # stay warm 5 min after the last job, then scale to zero
    retries=modal.Retries(max_retries=1, initial_delay=5.0),  # GPU container lost: rerun; run() wipes its outputs
)
class Rollout:
    """vLLM-served CADENA-RL policy. The model loads once per container, not per job."""

    @modal.enter()
    def start(self):
        self._start_server()

    def _start_server(self):
        import urllib.request

        self.vlog = open("/tmp/vllm.log", "w")  # local disk: open files on a Volume block reload()
        self.server = subprocess.Popen(
            ["vllm", "serve", f"{WEIGHTS}/rl", "--port", "8000", "--max-model-len", "8192",
             "--dtype", "bfloat16", "--no-enable-prefix-caching"],
            stdout=self.vlog, stderr=subprocess.STDOUT, start_new_session=True,
        )
        deadline = time.time() + 900
        while time.time() < deadline:
            if self.server.poll() is not None:
                raise RuntimeError("vLLM exited during startup:\n" + Path("/tmp/vllm.log").read_text()[-1500:])
            try:
                urllib.request.urlopen("http://127.0.0.1:8000/v1/models", timeout=2)
                print("[rollout] vLLM ready", flush=True)
                return
            except Exception:
                time.sleep(2)
        raise RuntimeError("vLLM not ready after 900 s")

    @modal.exit()
    def stop(self):
        if getattr(self, "server", None) and self.server.poll() is None:
            os.killpg(self.server.pid, signal.SIGTERM)

    @modal.method()
    def run(self, job_id: str):
        if self.server.poll() is not None:  # vLLM died since the last job: restart it
            self._start_server()
        runs_vol.reload()
        work = Path(RUNS, "jobs", job_id, "work")
        shutil.rmtree(work / "out", ignore_errors=True)  # never reuse a previous attempt
        log = Path("/tmp") / f"rollout-{job_id}.log"
        try:
            _run(["python", f"{CADENA}/inference/main.py",
                  "--base_urls", "http://127.0.0.1:8000",
                  "--inference_folder", str(work / "out" / "greedy"),
                  "--num_workers_per_gpu", "1",
                  "--model_name", f"{WEIGHTS}/rl",
                  "--max_rollout_steps", "20",
                  "--max_tokens", "500",
                  "--dataset_path", str(work / "hf" / "meshes"),
                  "--mode", "greedy",
                  "--get_metrics", "gms"],
                 log, timeout=600)
        finally:
            (work / "logs").mkdir(parents=True, exist_ok=True)
            if log.exists():
                shutil.copy(log, work / "logs" / "rollout.log")
            runs_vol.commit()


def _write_job(job_dir: Path, rec: dict):
    rec["updated"] = time.time()
    tmp = job_dir / "job.json.tmp"
    tmp.write_text(json.dumps(rec, indent=2))
    tmp.replace(job_dir / "job.json")
    runs_vol.commit()


@app.function(
    volumes={RUNS: runs_vol},
    cpu=4,
    memory=8192,
    timeout=1800,
    retries=modal.Retries(max_retries=1, initial_delay=5.0),  # container loss only; stages are idempotent
)
def run_job(job_id: str):
    """Normalize -> render -> rollout (GPU) -> DSL to CadQuery. Writes jobs/<id>/job.json at every stage."""
    import sys
    import traceback

    runs_vol.reload()
    job = Path(RUNS, "jobs", job_id)
    work = job / "work"
    rec = json.loads((job / "job.json").read_text())
    if rec.get("status") in ("done", "failed"):
        return rec["status"]

    def stage(name):
        rec.update(status="running", stage=name)
        _write_job(job, rec)
        print(f"[job {job_id}] {name}", flush=True)

    try:
        rec["attempt"] = rec.get("attempt", 0) + 1
        rec["worker_container"] = os.environ.get("MODAL_TASK_ID")  # debugging: `modal container logs/stop`
        shutil.rmtree(work, ignore_errors=True)  # a retry starts from the uploaded file only

        stage("normalize")
        mesh = work / "meshes" / "part.stl"
        _to_stl(job / "input" / rec["filename"], mesh)

        stage("render")
        _run(["python", f"{CADENA}/dataset/create_hf_dataset.py"], work / "logs" / "render.log", timeout=600,
             cwd=f"{CADENA}/dataset",
             env={**os.environ, "MESH_ROOT": str(work / "meshes"), "OUT_DIR": str(work / "hf"), "NUM_PROC": "1"})
        from datasets import load_from_disk

        if len(load_from_disk(str(work / "hf" / "meshes"))) != 1:
            raise RuntimeError("render produced no image for this mesh (see work/logs/render.log)")
        runs_vol.commit()

        stage("rollout")  # includes waiting for a GPU and, after idle, loading the model (minutes)
        Rollout().run.remote(job_id)
        runs_vol.reload()
        outs = [d for d in (work / "out" / "greedy").iterdir() if (d / "greedy.json").exists()]
        if len(outs) != 1:
            raise RuntimeError(f"expected one rollout result, found {len(outs)} (see work/logs/rollout.log)")
        greedy = json.loads((outs[0] / "greedy.json").read_text())

        stage("to_cadquery")
        sys.path.insert(0, "/opt")
        import to_cadquery as conv

        report = conv.convert_part(str(outs[0] / "greedy.json"), str(mesh), str(job / "result"))
        rewards = greedy.get("rewards") or [None]
        rec.update(status="done", stage="done", error=None, result={
            "cadquery_mm_py": (job / "result" / "cadquery_mm.py").read_text(),
            "cadena_program_py": (job / "result" / "cadena_program.py").read_text(),
            "cadena_iou": rewards[-1],
            "cadena_stop_reason": greedy.get("status"),
            "report": report,
        })
        _write_job(job, rec)
    except Exception as e:
        rec.update(status="failed", error=f"{type(e).__name__}: {e}"[:3000], trace=traceback.format_exc()[-3000:])
        _write_job(job, rec)
    return rec["status"]


@app.function(image=web_image, timeout=120, max_containers=2)
@modal.concurrent(max_inputs=20)
@modal.asgi_app(label="cadena-api")
def web():
    import datetime
    import io

    from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
    from fastapi.responses import PlainTextResponse

    api = FastAPI(title="CADENA mesh to CadQuery", version="1",
                  description="One CAD or mesh file in, one CadQuery program (mm) out. Send X-API-Key on every request.")
    key_cache: dict[str, tuple[float, dict | None]] = {}

    def lookup_key(h: str) -> dict | None:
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
        h = _key_hash(key)
        rec = lookup_key(h)
        if not rec or rec.get("revoked"):
            raise HTTPException(401, "invalid or revoked API key")
        return {"hash": h, **rec}

    def read_job(job_id: str, who: dict) -> dict:
        if not (len(job_id) == 32 and all(c in "0123456789abcdef" for c in job_id)):
            raise HTTPException(404, "no such job")
        try:
            rec = json.loads(b"".join(runs_vol.read_file(f"jobs/{job_id}/job.json")))
        except Exception:
            raise HTTPException(404, "no such job")
        if rec.get("owner") != who["hash"]:
            raise HTTPException(404, "no such job")
        if rec["status"] in ("queued", "running"):
            # the worker container was lost after its last retry: report it instead of hanging forever
            try:
                call_id = b"".join(runs_vol.read_file(f"jobs/{job_id}/call_id")).decode()
            except Exception:
                call_id = None  # just submitted; the id is written right after spawn
            try:
                if call_id:
                    modal.FunctionCall.from_id(call_id).get(timeout=0)
            except modal.exception.FunctionTimeoutError:
                rec.update(status="failed", error="job exceeded its time limit")
            except modal.exception.OutputExpiredError:
                rec.update(status="failed", error="job result expired before it finished")
            except (TimeoutError, modal.exception.TimeoutError):
                pass  # still running
            except Exception as e:
                rec.update(status="failed", error=f"worker crashed: {type(e).__name__}: {e}"[:1000])
        return rec

    def public(rec: dict) -> dict:
        keys = ("job_id", "status", "stage", "original_name", "created", "updated", "attempt", "error", "test", "result")
        return {k: rec[k] for k in keys if k in rec}

    @api.get("/health")
    def health():
        return {"ok": True}

    @api.get("/whoami")
    def whoami(who: dict = Depends(auth)):
        """Check a key without running anything."""
        day = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        limit = who.get("daily_limit", DEFAULT_DAILY_LIMIT)
        used = usage.get(f"{who['hash']}:{day}", 0)
        return {"name": who.get("name"), "daily_limit": limit, "used_today": used, "remaining_today": max(limit - used, 0)}

    def canned_result() -> dict:
        d = Path("/opt/test_result")
        return {"cadquery_mm_py": (d / "cadquery_mm.py").read_text(),
                "cadena_program_py": (d / "cadena_program.py").read_text(),
                "cadena_iou": None, "cadena_stop_reason": "test job: canned result, input not converted",
                "report": json.loads((d / "report.json").read_text())}

    @api.post("/jobs", status_code=202)
    def create_job(file: UploadFile = File(...), test: bool = False, who: dict = Depends(auth)):
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in INPUT_SUFFIXES:
            raise HTTPException(415, f"upload one file of type {', '.join(sorted(INPUT_SUFFIXES))} "
                                     f"(got {suffix or 'no extension'})")
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if not data:
            raise HTTPException(400, "empty file")
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"file over {MAX_UPLOAD_BYTES // 2**20} MB")

        job_id = uuid.uuid4().hex
        now = time.time()
        rec = {"job_id": job_id, "status": "queued", "stage": "queued", "filename": f"part{suffix}",
               "original_name": (file.filename or "")[:200], "owner": who["hash"], "key_name": who.get("name"),
               "created": now, "updated": now}

        if test:
            # Same validation and job flow, but done at once with a canned result:
            # nothing is converted, no GPU runs, and it isn't counted toward the daily limit.
            rec.update(status="done", stage="done", test=True, result=canned_result())
            with runs_vol.batch_upload() as up:
                up.put_file(io.BytesIO(json.dumps(rec).encode()), f"/jobs/{job_id}/job.json")
            return public(rec)

        day = datetime.datetime.now(datetime.timezone.utc).date().isoformat()  # limits reset 00:00 UTC
        counter = f"{who['hash']}:{day}"
        used = usage.get(counter, 0)
        if used >= who.get("daily_limit", DEFAULT_DAILY_LIMIT):
            raise HTTPException(429, "daily job limit reached for this key")
        usage[counter] = used + 1

        with runs_vol.batch_upload() as up:
            up.put_file(io.BytesIO(data), f"/jobs/{job_id}/input/part{suffix}")
            up.put_file(io.BytesIO(json.dumps(rec).encode()), f"/jobs/{job_id}/job.json")
        call = run_job.spawn(job_id)
        # separate file, so it never races the worker's job.json writes
        with runs_vol.batch_upload() as up:
            up.put_file(io.BytesIO(call.object_id.encode()), f"/jobs/{job_id}/call_id")
        return public(rec)

    @api.get("/jobs/{job_id}")
    def get_job(job_id: str, who: dict = Depends(auth)):
        return public(read_job(job_id, who))

    @api.get("/jobs/{job_id}/cadquery.py", response_class=PlainTextResponse)
    def get_cadquery(job_id: str, who: dict = Depends(auth)):
        rec = read_job(job_id, who)
        if rec["status"] != "done":
            raise HTTPException(409, f"job is {rec['status']}")
        return rec["result"]["cadquery_mm_py"]

    return api
