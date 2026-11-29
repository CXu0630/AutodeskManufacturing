"""The model's editable parameters: the entrypoint function's keyword defaults, overridden by request parameters.

Read statically with ast, so listing parameters never executes the model script.
"""

import ast
from pathlib import Path


def entrypoint_defaults(source: str, entrypoint: str) -> dict:
    """Literal keyword defaults of `def <entrypoint>(...)`. Non-literal defaults are skipped."""
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == entrypoint:
            args = node.args
            positional = args.args[len(args.args) - len(args.defaults):]
            pairs = list(zip(positional, args.defaults)) + [
                (a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults) if d is not None
            ]
            out = {}
            for arg, default in pairs:
                try:
                    out[arg.arg] = ast.literal_eval(default)
                except ValueError:
                    continue
            return out
    raise ValueError(f"entrypoint function {entrypoint!r} not found (module-level variables are not parametric)")


def current_parameters(request: dict, base_dir: Path) -> dict:
    """Effective parameter values for this request: defaults from the model file, then request overrides."""
    model = request["model"]
    source = (Path(base_dir) / model["path"]).read_text(encoding="utf-8")
    return {**entrypoint_defaults(source, model["entrypoint"]), **(model.get("parameters") or {})}
