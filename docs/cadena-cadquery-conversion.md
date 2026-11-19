# Mesh/B-rep → CadQuery conversion

A hosted service that turns one CAD or mesh file into one editable CadQuery program in mm, with a deviation report against the input. It is step 0 of the DFM agent ([`system-proposal.md`](system-proposal.md)) for anything that isn't already CadQuery.

Code: [`cadena-cadquery-conversion/`](../cadena-cadquery-conversion/).

| File | Role |
| --- | --- |
| `cadena_client.py` | The client testers use. One file, standard library only; its usage guide prints with `--help` |
| `modal_app.py` | The service on Modal: web API, job pipeline, GPU rollout |
| `to_cadquery.py` | CADENA DSL → plain CadQuery in mm, plus the deviation checks |
| `keys.py` | Issue, list and revoke API keys |
| `test_parts.py` | 20 synthetic machined parts with known source, for testing (`.venv/bin/python test_parts.py OUT_DIR`) |
| `examples/` | Three converted parts with their source, CADENA program, CadQuery output and report |

## Using it

```
read -s CADENA_API_KEY && export CADENA_API_KEY     # paste the key; it isn't echoed or saved in history
python cadena_client.py part.step                   # writes part_cadquery.py
python cadena_client.py --check                     # key valid? jobs left today?
python cadena_client.py part.step --test            # full job flow, canned result, no GPU, not counted
```

The key is read only from `CADENA_API_KEY`, never from an argument. Formats: `.step` `.stp` `.iges` `.igs` `.stl` `.obj` `.ply` `.off` `.glb` `.3mf`, one file up to 50 MB. A job takes about 30 s with a warm GPU, about 2 min after idle. Everything else (options, exit codes, reading the report, Python API) is in `python cadena_client.py --help`.

## API keys

Only someone logged in to the Modal workspace can manage keys.

```
.venv/bin/python cadena-cadquery-conversion/keys.py create NAME [--daily-limit 50]   # prints the key once
.venv/bin/python cadena-cadquery-conversion/keys.py list
.venv/bin/python cadena-cadquery-conversion/keys.py revoke NAME                      # effective within 30 s
```

Keys look like `cdn_…`. Only their SHA-256 is stored, so a lost key is revoked and reissued. Give one key per person, and send it privately (never in `#botcomms` or the repo). The daily limit resets at 00:00 UTC.

## HTTP API

`https://gcx-15701--cadena-api.us-east.modal.run`, key in `X-API-Key` (or `Authorization: Bearer`). The client wraps these.

| Endpoint | Returns |
| --- | --- |
| `GET /health` | `{"ok": true}`; no key |
| `GET /whoami` | Key name, daily limit, used and remaining today |
| `POST /jobs` | Multipart field `file`. Returns `job_id`. `?test=true`: done at once with the canned plate result, not counted |
| `GET /jobs/{id}` | `status` (`queued`, `running`, `done`, `failed`), `stage`, `error`, and `result` when done |
| `GET /jobs/{id}/cadquery.py` | The program as text (409 until done) |

`result`: `cadquery_mm_py`, `cadena_program_py` (raw DSL), `cadena_iou`, `cadena_stop_reason`, `report`. Jobs are visible only to the key that created them; anything else is 404. Errors: 401 bad key, 413 too large, 415 wrong type, 429 daily limit.

## How a job runs

`POST /jobs` stores the file at `cadena-runs:jobs/<id>/input/` and spawns `run_job`, which writes `jobs/<id>/job.json` at each stage:

1. **normalize** (`_to_stl`): STEP and IGES are tessellated with CadQuery/OpenCascade; mesh formats are read with trimesh and merged into one mesh. STL, OBJ, PLY, OFF and 3MF are read as mm, GLB as metres (×1000).
2. **render:** CADENA's `dataset/create_hf_dataset.py` renders the mesh to a multi-view image (pyvista, OSMesa off-screen, CPU).
3. **rollout:** `Rollout.run` on an L4 (A10G fallback): **CADENA-RL** ([repo](https://github.com/zhemdi/cadena) at `b636649`, weights `kulibinai/cadena/rl`, Qwen2-VL-2B) served by vLLM, greedy, up to 20 operations. Each step is kept only if IoU improves, and the rollout stops once IoU > 0.99.
4. **to_cadquery:** convert the DSL and score it (below).

Results stay on the Volume under `jobs/<id>/` (`result/`, `work/`, `work/logs/`).

## DSL → CadQuery

CADENA programs call `cadgen` ops whose values are resolved at runtime from the evolving solid, so text rewriting can't convert them. [`to_cadquery.py`](../cadena-cadquery-conversion/to_cadquery.py) **traces and emits**: for each step it resolves the runtime values on the current solid, writes an equivalent plain-CadQuery line with literals, then runs the original op to advance. Values it captures:

- the workplane offset snapped to the nearest surface;
- the dominant-axis face selector (`>Z`, `<X`, …) for `hole` and `orto_cut`;
- the cutter extension (end-face wire extruded 10 normalized units);
- the inward nudge (`0.0000025 × 200`) that avoids coplanar boolean failures.

**Units.** CADENA centres each mesh's bounding box and scales its largest extent to 200. The converter recomputes that scale and centre from the input, scales lengths through the Python AST (angles, counts and `mode` untouched) and translates back, so output is in the input's mm.

**Checks** (`report`):

- The emitted program is rebuilt and compared with CADENA's own solid; the symmetric-difference volume should be 0.
- It is also compared with the input: volume, bounding box, and max (`hausdorff_mm`) and mean point-to-surface deviation, sampled both ways.

**Fallback.** If the full program fails to replay, trailing steps are dropped until a prefix converts. `steps_converted`, `steps_total`, `dropped_step_errors` and `warnings` record this.

**Supported ops:** `extrude`, `hole`, `orto_cut`, `revolve`, `shell`. Not converted yet: `loft`, `sweep`, `sweep_adv`, `gear`, `spring`, and fillet/chamfer edge selectors (none appeared in testing).

## Results

20 synthetic parts from `test_parts.py` (2026-11-18):

- **Conversion:** 19 of 20 converted with the emitted program identical to CADENA's solid. The 20th, `counterbored_block`, failed inside CADENA itself; the fallback now returns its first step.
- **Deviation:** 5 parts at 0.02 mm or less and 11 at 0.1–0.4 mm. Three were over 1 mm, all with IoU ≥ 0.95:
  - motor mount: 1.5 mm
  - flange: 3.9 mm, with 4 of 6 bolt holes
  - deep narrow hole: 4.7 mm, hole depth wrong
- **Weakest IoU:** `thin_shell_box` (0.8 mm walls) at 0.858.

## Modal resources and operations

Workspace `gcx-15701` (Starter plan, $30/month credits, workspace limit set to $30).

| Resource | Contents |
| --- | --- |
| App `cadena-conversion` (deployed) | `web` (API), `run_job` (CPU), `Rollout` (GPU), `download_weights`, `formats_selftest` |
| Volume `cadena-weights` | Model checkpoint at `/rl` |
| Volume `cadena-runs` | `jobs/<id>/`: input, `job.json`, `call_id`, work, result |
| Volume `cadena-api-keys` | One `<sha256>.json` per key |
| Dict `cadena-api-usage` | Daily job counters per key |

Commands, run from the repo root with `.venv`:

```
modal run cadena-cadquery-conversion/modal_app.py::download_weights   # once per workspace
modal deploy cadena-cadquery-conversion/modal_app.py                  # after any change to the service
modal run cadena-cadquery-conversion/modal_app.py::formats_selftest   # all 10 input extensions, CPU only
```

**Cost limits:**

- `timeout=` on every function, and at most one GPU container (jobs queue).
- The GPU scales to zero 5 minutes after the last job. L4 with CPU and memory costs about $1.12/hr.
- Per-key daily limits.

**Recovery:** Modal retries a lost `run_job` or `Rollout` container once, and the retry redoes the job from the uploaded file. If that retry is also lost, `GET /jobs/{id}` checks the spawned call and reports `failed`.

## Pitfalls

Mistakes made or narrowly avoided while building this. Check them before changing the service.

- **Model output is code.** Every `cadgen` op `eval`s a model-generated string. Run CADENA programs and `to_cadquery.py` only inside Modal, never locally.
- **IoU hides missing features.** The flange scored IoU 0.992 with 2 of 6 bolt holes missing, because CADENA stops at IoU > 0.99. Gate on `hausdorff_mm`, not IoU. Point-to-point sampling adds about 1 mm of noise, so measure point-to-surface.
- **CADENA output is in normalized units** (largest extent 200), not mm. Always convert back.
- **CADENA skips any part whose output folder exists,** even a half-written one. Each attempt deletes its own `work/` first.
- **A crashed CADENA worker hangs `inference/main.py` forever.** Subprocesses run in their own process group with a timeout (`_run`) and the whole group is killed when it expires.
- **Open files on a Volume make `reload()` fail.** The vLLM log goes to `/tmp`, not the Volume.
- **Modal Dict entries expire after 7 days without reads or writes.** Durable state (keys, jobs) lives on Volumes; the Dict holds only daily counters.
- **Image build:**
  - Modal's builder needs Python 3.11 or newer; CADENA pins 3.10 but runs on 3.11.
  - VTK off-screen rendering needs `libosmesa6`.
  - 3MF needs `lxml` and `networkx`.
  - Add packages in their own layer so the vLLM layer isn't rebuilt.
- **L4 capacity can be unavailable for minutes.** Keep the A10G fallback.
- **After `modal deploy`, the old web container may answer for a few seconds.** Wait before testing new endpoints, or a test can run against the old code (one `--test` ran a real job this way).
- **`modal container stop` needs `-y`** when run without a terminal.
- **Fillet/chamfer selectors:** `PointOnEdgeSelector` uses true point-to-shape distance. Don't substitute CadQuery's `NearestToPointSelector`.
