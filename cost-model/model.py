"""B-rep encoder (UV-Net style) with feature-recognition and operation-count heads. Torch only.

Encoder: CNN over each face's UV grid and each edge's curve samples, then message passing
over the face-adjacency graph -> one embedding per face.
Heads:
  face_type  per face, FEATURE_TYPES (0 = not machined)
  face_dir   per face, primary approach direction of its feature (DIRECTIONS)
  edge_same  per adjacent face pair, same feature instance (-> instances by connected components)
  counts     per part, Poisson log-rates of [milling features, milling clamps, drilling features, drilling clamps]
"""

from __future__ import annotations

import numpy as np
import torch
from torch import nn

from vocab import DIRECTIONS, FEATURE_TYPES, HOLE_IDS

N_TYPES = len(FEATURE_TYPES)
N_DIRS = len(DIRECTIONS)
COUNT_KEYS = [("milling", "features"), ("milling", "clamps"), ("drilling", "features"), ("drilling", "clamps")]


def _mlp(*dims):
    layers = []
    for a, b in zip(dims, dims[1:]):
        layers += [nn.Linear(a, b), nn.ReLU()]
    return nn.Sequential(*layers[:-1])


class Encoder(nn.Module):
    def __init__(self, hidden: int = 128, layers: int = 4):
        super().__init__()
        self.face_cnn = nn.Sequential(
            nn.Conv2d(7, 32, 3, padding=1), nn.ReLU(),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(),
            nn.Conv2d(64, 64, 3, padding=1), nn.ReLU(),
            nn.AdaptiveAvgPool2d(1), nn.Flatten())
        self.edge_cnn = nn.Sequential(
            nn.Conv1d(6, 32, 3, padding=1), nn.ReLU(),
            nn.Conv1d(32, 64, 3, padding=1), nn.ReLU(),
            nn.AdaptiveAvgPool1d(1), nn.Flatten())
        self.face_in = _mlp(64 + 7, hidden, hidden)
        self.edge_in = _mlp(64, hidden, hidden)
        self.msg = nn.ModuleList(_mlp(3 * hidden, hidden, hidden) for _ in range(layers))
        self.upd = nn.ModuleList(_mlp(2 * hidden, hidden, hidden) for _ in range(layers))
        self.norm = nn.ModuleList(nn.LayerNorm(hidden) for _ in range(layers))

    def forward(self, b):
        h = self.face_in(torch.cat([self.face_cnn(b["face_grid"]), b["face_attr"]], 1))
        e = self.edge_in(self.edge_cnn(b["edge_grid"])) if b["edge_grid"].shape[0] else None
        src, dst = b["edge_index"]
        for msg, upd, norm in zip(self.msg, self.upd, self.norm):
            if e is None:
                break
            m = msg(torch.cat([h[src], h[dst], e], 1))
            agg = torch.zeros_like(h).index_add_(0, dst, m)
            deg = torch.zeros(h.shape[0], 1, device=h.device).index_add_(0, dst, torch.ones_like(m[:, :1])).clamp(min=1)
            h = norm(h + upd(torch.cat([h, agg / deg], 1)))
        return h, e


class OpsModel(nn.Module):
    def __init__(self, hidden: int = 128, layers: int = 4):
        super().__init__()
        self.enc = Encoder(hidden, layers)
        self.face_type = _mlp(hidden, hidden, N_TYPES)
        self.face_dir = _mlp(hidden, hidden, N_DIRS)
        self.edge_same = _mlp(3 * hidden, hidden, 1)
        self.material = nn.Embedding(2, 16)
        self.counts = _mlp(2 * hidden + 16 + 1, hidden, len(COUNT_KEYS))

    def forward(self, b):
        h, e = self.enc(b)
        src, dst = b["edge_index"]
        n_graphs = int(b["n_graphs"])
        gid = b["face_graph"]
        cnt = torch.zeros(n_graphs, 1, device=h.device).index_add_(0, gid, torch.ones_like(h[:, :1])).clamp(min=1)
        mean = torch.zeros(n_graphs, h.shape[1], device=h.device).index_add_(0, gid, h) / cnt
        mx = torch.stack([h[gid == k].max(0).values for k in range(n_graphs)])  # scatter-max is missing on MPS
        part = torch.cat([mean, mx, self.material(b["material"]), b["log_scale"][:, None]], 1)
        return {
            "face_type": self.face_type(h),
            "face_dir": self.face_dir(h),
            "edge_same": self.edge_same(torch.cat([h[src], h[dst], e], 1)).squeeze(1) if e is not None
                         else h.new_zeros(0),
            "counts": self.counts(part),  # log-rates
            "embedding": h,
        }


def collate(graphs: list[dict], device="cpu") -> dict:
    """Batch graphs into one disjoint graph (offset edge indices)."""
    off, fg, fa, ei, eg, gid = 0, [], [], [], [], []  # ei: edge_index shifted by the face offset
    labels = {k: [] for k in ("face_type", "face_dir", "edge_same", "face_inst")}
    counts, mats, scales = [], [], []
    inst_off = 0
    for k, g in enumerate(graphs):
        n = len(g["face_attr"])
        fg.append(g["face_grid"]); fa.append(g["face_attr"]); eg.append(g["edge_grid"])
        ei.append(g["edge_index"] + off); gid.append(np.full(n, k))
        for key in ("face_type", "face_dir", "edge_same"):
            if key in g:
                labels[key].append(g[key])
        if "face_inst" in g:
            fi = g["face_inst"].copy(); fi[fi >= 0] += inst_off; inst_off = max(inst_off, fi.max() + 1)
            labels["face_inst"].append(fi)
        counts.append([g.get("counts", {}).get(p, {}).get(c, 0) for p, c in COUNT_KEYS])
        mats.append(g["material"]); scales.append(np.log(g["scale"]))
        off += n
    t = lambda x, dt=torch.float32: torch.as_tensor(np.concatenate(x), dtype=dt, device=device)
    b = {
        "face_grid": t(fg), "face_attr": t(fa), "edge_grid": t(eg),
        "edge_index": torch.as_tensor(np.concatenate(ei, 1), dtype=torch.long, device=device),
        "face_graph": t(gid, torch.long), "n_graphs": len(graphs),
        "material": torch.as_tensor(mats, dtype=torch.long, device=device),
        "log_scale": torch.as_tensor(scales, dtype=torch.float32, device=device),
        "counts": torch.as_tensor(counts, dtype=torch.float32, device=device),
    }
    for key, dt in (("face_type", torch.long), ("face_dir", torch.long), ("edge_same", torch.float32), ("face_inst", torch.long)):
        if labels[key]:
            b[key] = t(labels[key], dt)
    return b


def decode(out: dict, b: dict, same_threshold: float = 0.5) -> list[dict]:
    """Model outputs -> per-graph features (instances) and operation counts.

    Instances: connected components of machined faces joined by edges with p(same) > threshold.
    Each instance takes the majority face type and approach direction of its faces.
    """
    ftype = out["face_type"].argmax(1).cpu().numpy()
    fdir = out["face_dir"].argmax(1).cpu().numpy()
    psame = torch.sigmoid(out["edge_same"]).cpu().numpy() if out["edge_same"].numel() else np.zeros(0)
    src, dst = b["edge_index"].cpu().numpy()
    gid = b["face_graph"].cpu().numpy()
    parent = list(range(len(ftype)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for s, d, p in zip(src, dst, psame):
        if p > same_threshold and ftype[s] and ftype[d]:
            parent[find(s)] = find(d)
    rates = torch.exp(out["counts"]).cpu().numpy()
    results = []
    for k in range(int(b["n_graphs"])):
        faces = np.where((gid == k) & (ftype > 0))[0]
        groups: dict[int, list[int]] = {}
        for i in faces:
            groups.setdefault(find(i), []).append(i)
        feats = []
        for members in groups.values():
            t = np.bincount(ftype[members], minlength=len(FEATURE_TYPES)).argmax()
            d = np.bincount(fdir[members], minlength=len(DIRECTIONS)).argmax()
            feats.append({"type": FEATURE_TYPES[t], "process": "drilling" if t in HOLE_IDS else "milling",
                          "direction": DIRECTIONS[d], "faces": [int(i) for i in members]})
        counts = {}
        for proc in ("milling", "drilling"):
            fs = [f for f in feats if f["process"] == proc]
            if fs:
                counts[proc] = {"features": len(fs), "clamps": len({f["direction"] for f in fs})}
        head = {f"{p}_{c}": float(r) for (p, c), r in zip(COUNT_KEYS, rates[k])}
        results.append({"features": feats, "counts": counts, "count_head": head})
    return results
