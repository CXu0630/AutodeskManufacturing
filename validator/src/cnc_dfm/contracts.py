"""Loading, schema validation and deterministic writing of the data contracts in schemas/."""

import json
from functools import cache
from pathlib import Path

import jsonschema
import yaml
from referencing import Registry, Resource

_BUNDLED = (
    Path(__file__).resolve().parent / "_data"
)  # filled by tools/export_skills.py for installs outside the repo
SCHEMA_DIR = (
    _BUNDLED / "schemas"
    if (_BUNDLED / "schemas").is_dir()
    else Path(__file__).resolve().parents[2] / "schemas"
)


class ContractError(ValueError):
    """A document does not match its schema, or a reference inside it is invalid."""


def load(path) -> dict:
    path = Path(path)
    if not path.exists():
        raise ContractError(f"{path} not found")
    text = path.read_text(encoding="utf-8")
    try:
        return yaml.safe_load(text) if path.suffix in (".yaml", ".yml") else json.loads(text)
    except (yaml.YAMLError, json.JSONDecodeError) as err:
        raise ContractError(
            f"{path} is not valid {'YAML' if path.suffix in ('.yaml', '.yml') else 'JSON'}: {err}"
        ) from None


@cache
def _registry():
    schemas = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(SCHEMA_DIR.glob("*.schema.json"))]
    by_name = {s["$id"].rsplit("/", 1)[1].removesuffix(".schema.json"): s for s in schemas}
    return by_name, Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)


def validate(doc, schema_name: str, what: str = "document") -> dict:
    by_name, registry = _registry()
    v = jsonschema.Draft202012Validator(by_name[schema_name], registry=registry)
    errors = sorted(v.iter_errors(doc), key=lambda e: list(e.absolute_path))
    if errors:
        lines = [f"  {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in errors[:10]]
        raise ContractError(f"{what} does not match {schema_name}:\n" + "\n".join(lines))
    return doc


def load_validated(path, schema_name: str) -> dict:
    return validate(load(path), schema_name, str(path))


def _round(x):
    if isinstance(x, float):
        r = round(x, 3)
        return 0.0 if r == 0 else r  # no "-0.0"
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_round(v) for v in x]
    return x


def dumps(doc) -> str:
    """Byte-stable JSON: sorted keys, floats rounded to 0.001, LF, trailing newline."""
    return json.dumps(_round(doc), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write(doc, path, schema_name: str | None = None) -> Path:
    if schema_name:
        validate(_round(doc), schema_name, str(path))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(dumps(doc).encode("utf-8"))
    return path
