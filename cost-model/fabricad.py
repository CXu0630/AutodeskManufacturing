"""Load FabriCAD samples (preview or 1k-detailed release) into plain records.

Standard library only. Format reference: data/FabriCAD/data/README.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_ROOT = Path(__file__).parent / "data" / "FabriCAD" / "data" / "preview"

# German process names in the files -> English.
PROCESSES = {
    "initWorkingstep": "init",
    "liefern": "delivery",
    "drehen": "turning",
    "bohren": "drilling",
    "fräsen": "milling",
    "schweißen": "welding",
    "schleifen": "grinding",
    "prüfen": "testing",
    "kontrollieren": "inspection",
}
SUBTRACTIVE = {"milling", "drilling", "turning"}


@dataclass
class Feature:
    substep: str          # "X.Y", matches substep_X.Y.STEP
    text: str             # German description, e.g. "Rechteckige Tasche mit ..."
    volume: float         # mm^3 removed (welding: added), positive
    duration: float       # min, cutting time of this feature alone
    tool: str | None      # e.g. "Spiralbohrer"
    tool_diameter: float | None  # mm
    feed: float | None    # vf [m/min]
    depth: float | None   # ap [mm]
    removal_rate: float | None  # ZSV [mm^3/min]
    seam_length: float | None   # welding only [mm]


@dataclass
class Step:
    nr: int
    process: str          # English name, see PROCESSES
    workstation: str
    qualification: int
    cost: float           # EUR (header says $, values are EUR)
    duration: float       # min
    volume_after: float   # mm^3
    features: list[Feature] = field(default_factory=list)
    time: dict[str, float] = field(default_factory=dict)  # comp_time_step_X.csv, units stripped
    cost_split: dict[str, float] = field(default_factory=dict)  # comp_cost_step_X.csv

    @property
    def clamps(self) -> int | None:
        v = self.time.get("Total clamp op.")
        return None if v is None else int(v)

    @property
    def tool_changes(self) -> int | None:
        v = self.time.get("Tool exchanges")
        return None if v is None else int(v)


@dataclass
class Sample:
    id: str
    path: Path
    material: str         # "Baustahl" (structural steel) or "Aluminiumlegierungen"
    stock: tuple[float, ...]  # Abmaße: 3 values = box LxWxH, 2 values = cylinder
    steps: list[Step]

    @property
    def geometry(self) -> Path:
        return self.path / f"geometry_{self.id}.STEP"

    def substep_file(self, substep: str) -> Path:
        return self.path / "interim" / "substeps" / f"substep_{substep}.STEP"

    @property
    def stock_volume(self) -> float:
        return self.steps[0].volume_after


def _rows(path: Path) -> list[list[str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [l.split(";") for l in lines if l.strip()]


def _num(s: str) -> float | None:
    s = s.strip()
    return None if s in ("-", "", "null") else float(s)


def _keyvalues(path: Path) -> dict[str, float]:
    out = {}
    for key, value in _rows(path)[1:]:
        m = re.match(r"\s*([-+\d.eE]+)", value)  # values carry units: "13.2889[EUR]"
        out[key.strip()] = float(m.group(1))
    return out


def _feature(cols: dict[str, str]) -> Feature:
    m = re.match(r"\s*(.*?)\s*\(([^)]*)\)\s*$", cols["Werkzeug[mm](D)"])  # "Spiralbohrer (10.0)"
    tool, dia = (m.group(1), _num(m.group(2))) if m else (None, None)
    seam = cols["Schweißnaht [mm]"].replace("[mm]", "")
    return Feature(
        substep=cols["Subschritt"],
        text=cols["Kurztext"],
        volume=abs(float(cols["Volumen[mm^3]"])),
        duration=float(cols["Dauer[min]"]),
        tool=None if tool in (None, "-") else tool,
        tool_diameter=dia,
        feed=_num(cols["vf[m/min]"]),
        depth=_num(cols["ap[mm]"]),
        removal_rate=_num(cols["ZSV[mm^3/min]"]),
        seam_length=_num(seam),
    )


def load_sample(path: Path) -> Sample:
    path = Path(path)
    sub = path / "interim" / "substeps"
    meta_hdr, meta = _rows(path / "plan_metadata.csv")[:2]
    meta = dict(zip(meta_hdr, meta))

    frows = _rows(sub / "features.csv") if (sub / "features.csv").exists() else []
    fhdr = [h.strip() for h in frows[0]] if frows else []  # tool header has a leading space
    feats: dict[int, list[Feature]] = {}
    for r in frows[1:]:
        cols = dict(zip(fhdr, r))
        feats.setdefault(int(cols["Arbeitsschritt"]), []).append(_feature(cols))

    steps = []
    phdr, *prows = _rows(path / "plan.csv")
    for r in prows:
        c = dict(zip(phdr, r))
        nr = int(c["Nr."])
        if nr == 0:  # initWorkingstep bookkeeping row
            continue
        tf, cf = sub / f"comp_time_step_{nr}.csv", sub / f"comp_cost_step_{nr}.csv"
        steps.append(Step(
            nr=nr,
            process=PROCESSES[c["Schritt"]],
            workstation=c["Arbeitsplatz"],
            qualification=int(c["Qualifikation"]),
            cost=float(c["Kosten[($)]"]),
            duration=float(c["Dauer[min]"]),
            volume_after=float(c["Volumen[mm^3]"]),
            features=feats.get(nr, []),
            time=_keyvalues(tf) if tf.exists() else {},
            cost_split=_keyvalues(cf) if cf.exists() else {},
        ))

    return Sample(
        id=meta["ArtikelNr"],
        path=path,
        material=meta["Material"],
        stock=tuple(float(x) for x in meta["Abmaße"].split("x")),
        steps=steps,
    )


def load_all(root: Path = DEFAULT_ROOT) -> list[Sample]:
    return [load_sample(p) for p in sorted(Path(root).iterdir()) if (p / "plan.csv").exists()]
