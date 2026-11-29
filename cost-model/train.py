"""Train the B-rep operations model on graphs from dataset.py. Runs locally or on Modal.

    python train.py --data data/graphs/preview --out runs/preview [--epochs 300] [--overfit]

Split is by FabriCAD sample (all segments of a sample on one side). Metrics on the
validation split, next to the rule baseline (estimate.py) on the same graphs:
face type / direction accuracy, same-feature edge F1, exact features and clamps per
process, and price error (pricing.step_price with the predicted counts).
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import pickle
import random
import statistics as st
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from model import COUNT_KEYS, OpsModel, collate, decode
from pricing import load_shop, step_price
from vocab import DIRECTIONS

# 48 signed axis permutations (rotations and mirrors by 90 degrees)
SYMMETRIES = [np.diag(s) @ np.eye(3)[list(p)] for p in itertools.permutations(range(3))
              for s in itertools.product((1, -1), repeat=3)]
_AXES = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]])


def augment(g: dict, R: np.ndarray) -> dict:
    """Rotate/mirror a graph: coordinates, normals, tangents and direction labels."""
    g = dict(g)
    fg = g["face_grid"].copy()
    fg[:, 0:3] = np.einsum("ij,fjuv->fiuv", R, fg[:, 0:3])
    fg[:, 3:6] = np.einsum("ij,fjuv->fiuv", R, fg[:, 3:6])
    eg = g["edge_grid"].copy()
    if len(eg):
        eg[:, 0:3] = np.einsum("ij,ejk->eik", R, eg[:, 0:3])
        eg[:, 3:6] = np.einsum("ij,ejk->eik", R, eg[:, 3:6])
    g["face_grid"], g["edge_grid"] = fg, eg
    new = (_AXES @ R.T).round().astype(int)  # where each axis direction goes
    remap = {i: next(j for j, a in enumerate(_AXES) if (a == new[i]).all()) for i in range(6)}
    fd = g["face_dir"].copy()
    for i, j in remap.items():
        fd[g["face_dir"] == i] = j
    g["face_dir"] = fd
    return g


def split(graphs: list[dict], val_frac: float, seed: int) -> tuple[list, list]:
    def bucket(sample):
        return int(hashlib.sha256(f"{seed}:{sample}".encode()).hexdigest(), 16) % 1000 / 1000
    val = [g for g in graphs if bucket(g["sample"]) < val_frac]
    return [g for g in graphs if bucket(g["sample"]) >= val_frac], val


def losses(out: dict, b: dict) -> dict:
    mach = b["face_type"] > 0
    l = {"type": F.cross_entropy(out["face_type"], b["face_type"]),
         "count": F.poisson_nll_loss(out["counts"], b["counts"], log_input=True)}
    l["dir"] = F.cross_entropy(out["face_dir"][mach], b["face_dir"][mach]) if mach.any() else out["face_dir"].sum() * 0
    src, dst = b["edge_index"]
    both = mach[src] & mach[dst]
    l["edge"] = (F.binary_cross_entropy_with_logits(out["edge_same"][both], b["edge_same"][both])
                 if both.any() else out["edge_same"].sum() * 0)
    l["total"] = l["type"] + l["dir"] + l["edge"] + l["count"]
    return l


def price(counts: dict, g: dict, shop: dict) -> float:
    """Segment price from operation counts; cutting time from geometry, threads from the labels."""
    threads = [t for s in g["steps"] for t in s["threads_mm"]]
    total = 0.0
    for proc, c in counts.items():
        if c["features"]:
            total += step_price(proc, c["features"], c["clamps"], g["rule_cut_min"].get(proc, 0.0), shop,
                                threads if proc == "drilling" else ())["cost"]
    return total


@torch.no_grad()
def evaluate(model, graphs: list[dict], device, shop: dict) -> dict:
    model.eval()
    if not graphs:
        return {}
    b = collate(graphs, device)
    out = model(b)
    dec = decode(out, b)
    ft, fd = out["face_type"].argmax(1), out["face_dir"].argmax(1)
    mach = b["face_type"] > 0
    src, dst = b["edge_index"]
    both = mach[src] & mach[dst]
    ps = (torch.sigmoid(out["edge_same"]) > 0.5)[both]
    ys = b["edge_same"][both] > 0.5
    tp = (ps & ys).sum().item()
    f1 = 2 * tp / max(1, ps.sum().item() + ys.sum().item())
    res = {"face_type_acc": (ft == b["face_type"]).float().mean().item(),
           "machined_face_type_acc": (ft[mach] == b["face_type"][mach]).float().mean().item(),
           "machined_detect_acc": ((ft > 0) == mach).float().mean().item(),
           "face_dir_acc": (fd[mach] == b["face_dir"][mach]).float().mean().item(),
           "edge_same_f1": f1}
    def head(k, g):  # counts straight from the Poisson head (rounded rates)
        c = {p: {} for p, _ in COUNT_KEYS}
        for (p, n), r in zip(COUNT_KEYS, (dec[k]["count_head"][f"{p}_{n}"] for p, n in COUNT_KEYS)):
            c[p][n] = int(round(r))
        return {p: v for p, v in c.items() if v["features"] > 0}

    sources = (("model", lambda k, g: dec[k]["counts"]), ("head", head), ("rule", lambda k, g: g["rule_counts"]))
    for name, pred_of in sources:
        exact = {f"{p}_{c}": [] for p, c in COUNT_KEYS}
        perr = []
        for k, g in enumerate(graphs):
            pred = pred_of(k, g)
            for p, c in COUNT_KEYS:
                if p in g["counts"]:
                    exact[f"{p}_{c}"].append(pred.get(p, {}).get(c, 0) == g["counts"][p][c])
            true = sum(s["cost"] for s in g["steps"])
            perr.append(abs(price(pred, g, shop) - true) / true)
        for key, v in exact.items():
            if v:
                res[f"{name}_{key}_exact"] = sum(v) / len(v)
        res[f"{name}_price_err_median"] = st.median(perr)
        res[f"{name}_price_err_max"] = max(perr)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=300)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--hidden", type=int, default=128)
    ap.add_argument("--layers", type=int, default=4)
    ap.add_argument("--val-frac", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--overfit", action="store_true", help="train and evaluate on all graphs")
    ap.add_argument("--no-augment", action="store_true")
    ap.add_argument("--exclude-welded", action="store_true")
    ap.add_argument("--eval-every", type=int, default=25)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--test", type=Path, help="extra graphs evaluated at every eval, never trained on (e.g. FabriCAD)")
    a = ap.parse_args(argv)

    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    device = (("cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu")
              if a.device == "auto" else a.device)
    graphs = [pickle.loads(p.read_bytes()) for p in sorted(a.data.glob("*.pkl"))]
    if a.exclude_welded:
        graphs = [g for g in graphs if not g["welded"]]
    train, val = (graphs, graphs) if a.overfit else split(graphs, a.val_frac, a.seed)
    print(f"{len(graphs)} graphs: {len(train)} train, {len(val)} val ({len({g['sample'] for g in val})} samples), device {device}")
    test = [pickle.loads(p.read_bytes()) for p in sorted(a.test.glob("*.pkl"))] if a.test else []
    if a.exclude_welded:
        test = [g for g in test if not g["welded"]]
    if test:
        print(f"{len(test)} test graphs from {a.test}")

    shop = load_shop()
    model = OpsModel(a.hidden, a.layers).to(device)
    print(f"{sum(p.numel() for p in model.parameters()) / 1e6:.2f}M parameters")
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs)
    a.out.mkdir(parents=True, exist_ok=True)
    history, best, t0 = [], None, time.time()
    for epoch in range(1, a.epochs + 1):
        model.train()
        random.shuffle(train)
        tot = {}
        for i in range(0, len(train), a.batch):
            gs = train[i:i + a.batch]
            if not a.no_augment:
                gs = [augment(g, SYMMETRIES[random.randrange(len(SYMMETRIES))]) for g in gs]
            b = collate(gs, device)
            l = losses(model(b), b)
            opt.zero_grad(); l["total"].backward(); opt.step()
            for k, v in l.items():
                tot[k] = tot.get(k, 0.0) + v.item() * len(gs)
        sched.step()
        row = {"epoch": epoch, **{f"train_{k}": v / len(train) for k, v in tot.items()}}
        if epoch % a.eval_every == 0 or epoch == a.epochs:
            row.update({f"val_{k}": v for k, v in evaluate(model, val, device, shop).items()})
            if test:
                row.update({f"test_{k}": v for k, v in evaluate(model, test, device, shop).items()})
            score = row.get("val_model_price_err_median", 0) - row.get("val_machined_face_type_acc", 0)
            if best is None or score < best[0]:
                best = (score, epoch)
                torch.save({"model": model.state_dict(), "args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(a).items()}},
                           a.out / "best.pt")
            print(f"epoch {epoch} ({time.time() - t0:.0f}s) loss {row['train_total']:.3f} | " +
                  " ".join(f"{k[4:]}={v:.2f}" for k, v in row.items() if k.startswith("val_")) +
                  "".join(f" | test {k[5:]}={v:.2f}" for k, v in row.items() if k.startswith("test_")
                          and k[5:] in ("machined_face_type_acc", "face_dir_acc", "model_milling_clamps_exact",
                                        "model_drilling_clamps_exact", "model_price_err_median", "rule_price_err_median")))
        history.append(row)
    torch.save({"model": model.state_dict(), "args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(a).items()}}, a.out / "last.pt")
    best_row = next((r for r in history if r["epoch"] == best[1]), None) if best else None
    summary = {"best_epoch": best[1] if best else None, "final": history[-1], "best": best_row,
               "train_samples": sorted({g["sample"] for g in train}), "val_samples": sorted({g["sample"] for g in val})}
    (a.out / "history.json").write_text(json.dumps(history, indent=1))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    main()
