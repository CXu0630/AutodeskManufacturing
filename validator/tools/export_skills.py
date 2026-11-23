"""Build dist/cnc-dfm-skills/: the six skills, the vendored cnc_dfm package (with its schemas and ruleset inside),
requirements.txt, a minimal pyproject.toml, INSTALL.md and a runnable examples/ folder. Works outside this repo.

  python tools/export_skills.py [--out dist/cnc-dfm-skills]
"""

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ["cnc-dfm-validate", "cadquery-geometry-probe", "cnc-dfm-rules", "cnc-dfm-review", "cnc-dfm-report",
          "cnc-dfm-fix-brief"]  # fmt: skip
EXAMPLE_FILES = ["fixtures/models", "fixtures/examples/shop_profile.shop_a.yaml", "fixtures/examples/override.shop_a.yaml",
                 "fixtures/golden"]  # fmt: skip
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info", ".DS_Store")

PYPROJECT = """[build-system]
requires = ["setuptools>=69"]
build-backend = "setuptools.build_meta"

[project]
name = "cnc-dfm"
version = "{version}"
description = "CadQuery CNC milling DFM validator (vendored for the cnc-dfm skills)"
requires-python = ">=3.11,<3.13"
dependencies = ["cadquery==2.5.2", "jsonschema>=4.21", "pyyaml>=6"]

[project.scripts]
cnc-dfm = "cnc_dfm.cli:main"

[tool.setuptools.packages.find]
include = ["cnc_dfm*"]

[tool.setuptools.package-data]
"*" = ["_data/**/*"]
"""

INSTALL = """# cnc-dfm skills: install

Six Agent Skills for checking CadQuery parts against a CNC milling DFM ruleset, plus the `cnc-dfm` command they
call. Python 3.11 or 3.12.

## 1. Install the command

```
python -m venv .venv
.venv/bin/python -m pip install .          # Windows: .venv\\Scripts\\python -m pip install .
.venv/bin/cnc-dfm coverage --out coverage.md
```

`pip install -r requirements.txt` installs only the dependencies, if you vendor `cnc_dfm/` another way.

## 2. Install the skills

Copy the folders in `skills/` to wherever your agent loads skills from (for Claude Code: `.claude/skills/` in a
project or `~/.claude/skills/`). Each folder is self-contained; `cnc-dfm-review/scripts/cross_check.py` needs the
`cnc-dfm` package from step 1 in the Python that runs it.

## 3. Try it

```
cd examples
../.venv/bin/cnc-dfm run --request fixtures/golden/mixed/request.yaml
../.venv/bin/cnc-dfm report --request fixtures/golden/mixed/request.yaml
```

Outputs land in `examples/runs/golden-mixed/iter-1/`. `results.json` and `brief.json` should match
`fixtures/golden/mixed/expected/iter-1/` byte for byte.

Contracts (JSON Schemas) are in `cnc_dfm/_data/schemas/`; the ruleset is `cnc_dfm/_data/rules/cnc_milling_rules.yaml`.
"""


def export(out: Path) -> Path:
    if out.exists():
        shutil.rmtree(out)
    pkg = out / "cnc_dfm"
    shutil.copytree(ROOT / "src" / "cnc_dfm", pkg, ignore=IGNORE)
    shutil.copytree(ROOT / "schemas", pkg / "_data" / "schemas", ignore=IGNORE)
    rules = pkg / "_data" / "rules"
    rules.mkdir(parents=True)
    for name in (
        "cnc_milling_rules.yaml",
        "cnc_milling_rules.json",
        "cnc_milling_rules.schema.json",
        "README.md",
    ):
        shutil.copy(ROOT / "rules" / name, rules / name)
    for name in SKILLS:
        shutil.copytree(ROOT.parent / ".claude" / "skills" / name, out / "skills" / name, ignore=IGNORE)
    for rel in EXAMPLE_FILES:
        src, dst = ROOT / rel, out / "examples" / rel
        if src.is_dir():
            shutil.copytree(src, dst, ignore=IGNORE)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, dst)
    version = next(
        line.split('"')[1]
        for line in (ROOT / "pyproject.toml").read_text().splitlines()
        if line.startswith("version")
    )
    (out / "pyproject.toml").write_text(PYPROJECT.format(version=version))
    (out / "requirements.txt").write_text("cadquery==2.5.2\njsonschema>=4.21\npyyaml>=6\n")
    (out / "INSTALL.md").write_text(INSTALL)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=str(ROOT / "dist" / "cnc-dfm-skills"))
    print(export(Path(p.parse_args(argv).out)))


if __name__ == "__main__":
    main()
