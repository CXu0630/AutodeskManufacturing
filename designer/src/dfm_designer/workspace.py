"""The designer's workbench for one brief: candidate models and the tools the LLM calls on them.

A candidate is (source, parameter overrides). The source is the original model or the draft, a working copy the
LLM edits with `edit_source`. Every tool is deterministic and independent of the LLM, so it can be tested alone.
Paths in the request are relative to the validator's working directory (the cwd), as with cnc-dfm.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from cnc_dfm import contracts
from cnc_dfm import request as vrequest
from cnc_dfm.geometry.loader import ModelError

from . import geometry
from .brief import WorkList
from .model import entrypoint_defaults


class ToolError(ValueError):
    """A tool call that cannot be carried out; its message goes back to the model as an error result."""


@dataclass
class ToolResult:
    text: str
    images: list[bytes] = field(default_factory=list)


def _json(doc) -> str:
    return json.dumps(doc, separators=(",", ":"), sort_keys=True)


def numbered(source: str) -> str:
    return "\n".join(f"{i:4d}| {line}" for i, line in enumerate(source.splitlines(), 1))


class Workspace:
    def __init__(self, request: dict, work: WorkList, source: str, parameters: dict, runs_dir: Path = Path("runs")):
        self.request = request
        self.work = work
        self.original = source
        self.draft = source
        self.parameters = dict(parameters)  # effective values of the original model
        self.entrypoint = request["model"]["entrypoint"]
        self.previous_report = (
            Path(runs_dir) / request["request_id"] / f"iter-{request['iteration']}" / "report.json"
        )
        self._shapes: dict[str, object] = {}
        self._evals: dict[str, dict] = {}

    # --- candidates ------------------------------------------------------------------------------------------

    def source_for(self, use_draft: bool) -> str:
        return self.draft if use_draft else self.original

    def overrides(self, use_draft: bool, changes: dict | None) -> dict:
        """Full parameter overrides for a candidate: the request's own, then the proposed changes."""
        base = dict(self.request["model"].get("parameters") or {})
        changes = dict(changes or {})
        available = set(self._defaults(self.source_for(use_draft)))
        unknown = sorted(set(changes) - available)
        if unknown:
            raise ToolError(f"not parameters of {self.entrypoint}(): {unknown}; available: {sorted(available)}")
        locked = sorted(set(changes) & self.work.locked_parameters)
        if locked:
            raise ToolError(f"locked parameters (drive critical features) cannot change: {locked}")
        return {**{k: v for k, v in base.items() if k in available}, **changes}

    def _defaults(self, source: str) -> dict:
        try:
            return entrypoint_defaults(source, self.entrypoint)
        except SyntaxError as err:
            raise ToolError(f"source does not parse: {err.msg} (line {err.lineno})") from None
        except ValueError as err:
            raise ToolError(str(err)) from None

    def _key(self, source: str, overrides: dict) -> str:
        return hashlib.sha256((source + "\0" + _json(overrides)).encode()).hexdigest()

    def shape(self, use_draft: bool = False, changes: dict | None = None):
        src = self.source_for(use_draft)
        ov = self.overrides(use_draft, changes)
        key = self._key(src, ov)
        if key not in self._shapes:
            try:
                self._shapes[key] = geometry.build(src, self.entrypoint, ov)
            except ModelError as err:
                raise ToolError(f"model failed to build: {err}") from None
        return self._shapes[key]

    def issue_markers(self) -> list[dict]:
        out, seen = [], set()
        for i in self.work.issues:
            loc = i["feature"].get("locator") or {}
            p = loc.get("point_mm")
            if p is None:
                continue
            key = (i["rule"]["id"], tuple(round(c, 1) for c in p))
            if key in seen:
                continue
            seen.add(key)
            out.append({"label": i["rule"]["id"], "point_mm": p})
        return out

    # --- tools: source -----------------------------------------------------------------------------------------

    def view_source(self, use_draft: bool = True) -> ToolResult:
        src = self.source_for(use_draft)
        label = "draft" if use_draft else "original"
        changed = " (unchanged from original)" if use_draft and self.draft == self.original else ""
        return ToolResult(f"{label} source{changed}:\n{numbered(src)}")

    def edit_source(self, old_str: str, new_str: str) -> ToolResult:
        n = self.draft.count(old_str)
        if n != 1:
            raise ToolError(f"old_str must occur exactly once in the draft; it occurs {n} times")
        new = self.draft.replace(old_str, new_str)
        try:
            ast.parse(new)
        except SyntaxError as err:
            raise ToolError(f"edit rejected, draft would not parse: {err.msg} (line {err.lineno})") from None
        self.draft = new
        try:
            params = self._defaults(new)
        except ToolError as err:
            return ToolResult(f"edit applied, but: {err}")
        return ToolResult(f"edit applied. Draft {self.entrypoint}() parameters: {_json(params)}")

    def reset_source(self) -> ToolResult:
        self.draft = self.original
        return ToolResult("draft reset to the original source")

    # --- tools: geometry -----------------------------------------------------------------------------------------

    def build_part(self, use_draft=False, changes=None) -> ToolResult:
        s = self.shape(use_draft, changes)
        return ToolResult(_json({"overrides": self.overrides(use_draft, changes), **geometry.stats(s)}))

    def render_views(self, views, use_draft=False, changes=None, mark_issues=True, markers=None) -> ToolResult:
        s = self.shape(use_draft, changes)
        marks = (self.issue_markers() if mark_issues else []) + list(markers or [])
        title = f"{'draft' if use_draft else 'original'} {_json(changes or {})}"
        png = geometry.render_views(s, tuple(views), marks, title)
        return ToolResult(f"rendered {', '.join(views)}; {_json(geometry.stats(s))}", [png])

    def section_view(self, axis, offsets, use_draft=False, changes=None, mark_issues=False) -> ToolResult:
        if not 1 <= len(offsets) <= 4:
            raise ToolError("give 1 to 4 offsets")
        s = self.shape(use_draft, changes)
        png, info = geometry.render_sections(s, axis, offsets, self.issue_markers() if mark_issues else [])
        return ToolResult(_json(info), [png])

    def measure_line(self, point_mm, direction, use_draft=False, changes=None) -> ToolResult:
        s = self.shape(use_draft, changes)
        if not any(direction):
            raise ToolError("direction must be non-zero")
        segs = geometry.Rays(s).segments(point_mm, direction)
        return ToolResult(_json({
            "line": {"through_mm": point_mm, "direction": direction},
            "material_segments": segs,
            "note": "each segment is solid material along the line; gaps between segments are empty space "
                    "(pockets, holes, outside). t is the signed distance from point_mm along direction.",
        }))

    def inspect_features(self, use_draft=False, changes=None, types=None) -> ToolResult:
        inv, _ = self._evaluate(use_draft, changes, with_report=False)
        feats = [f for f in inv["features"] if not types or f["type"] in types]
        rows = [{"id": f["feature_id"], "type": f["type"], "subtype": f.get("subtype"),
                 "point_mm": f["location"].get("point_mm"), "axis": f["location"].get("axis"),
                 "access": f.get("access_directions"), "critical": f.get("critical_feature_id"),
                 "parameters": f.get("parameters"), "adjacent": f.get("adjacent_feature_ids")}
                for f in feats if f["type"] != "machined_surface" or types]
        skipped = sum(1 for f in feats if f["type"] == "machined_surface") if not types else 0
        return ToolResult(_json({"features": rows, "bindings": inv["bindings"],
                                 "machined_surfaces_omitted": skipped}))

    # --- tools: validation and cost ----------------------------------------------------------------------------

    def _candidate_request(self, use_draft: bool, changes: dict | None, model_path: str | None) -> dict:
        req = copy.deepcopy(self.request)
        req["iteration"] = self.request["iteration"] + 1
        req["previous_report"] = str(self.previous_report) if self.previous_report.exists() else None
        req["model"]["parameters"] = self.overrides(use_draft, changes)
        if model_path:
            req["model"]["path"] = model_path
        return contracts.validate(req, "validation_request", "candidate request")

    def _evaluate(self, use_draft, changes, with_report=True):
        import tempfile

        from cnc_dfm.evaluate import evaluate_request
        from cnc_dfm.geometry.probe import probe
        from cnc_dfm.report import build as build_report

        src = self.source_for(use_draft)
        key = self._key(src, self.overrides(use_draft, changes)) + str(with_report)
        if key in self._evals:
            return self._evals[key]
        with tempfile.TemporaryDirectory() as tmp:
            path = None
            if use_draft and self.draft != self.original:
                path = str(Path(tmp) / "candidate.py")
                Path(path).write_text(src, encoding="utf-8")
            req = self._candidate_request(use_draft, changes, path)
            ctx = vrequest.resolve(req)
            try:
                inv = probe(req, ctx)
            except ModelError as err:
                raise ToolError(f"model failed to build: {err}") from None
            if not with_report:
                out = (inv, None)
            else:
                results = evaluate_request(req, ctx, inv)
                previous = contracts.load_validated(req["previous_report"], "report") if req["previous_report"] else None
                report, brief, _ = build_report(req, ctx, inv, results, None, previous)
                out = (inv, (report, brief))
        self._evals[key] = out
        return out

    def evaluate_candidate(self, use_draft=False, changes=None) -> ToolResult:
        """The validator's deterministic checks on a candidate, compared with the current iteration."""
        _, (report, brief) = self._evaluate(use_draft, changes)
        current = {i["issue_id"] for i in self.work.issues}
        issues = [{"issue_id": i["issue_id"], "severity": i["severity"], "rule": i["rule"]["id"],
                   "parameter": i["check"]["parameter"], "measured": i["check"]["measured"],
                   "operator": i["check"]["operator"], "required": i["check"]["required"],
                   "margin": i["check"]["margin"], "feature": i["feature"]["feature_id"],
                   "point_mm": (i["feature"].get("locator") or {}).get("point_mm"),
                   "status": "persisting" if i["issue_id"] in current else "NEW"}
                  for i in brief["issues"]]
        diff = report.get("diff") or {}
        return ToolResult(_json({
            "verdict": report["verdict"],
            "counts": report["counts"],
            "issues": issues,
            "resolved_issue_ids": sorted(current - {i["issue_id"] for i in brief["issues"]}),
            "critical_regressions": diff.get("critical_regressions", []),
            "critical_features": [{k: cf[k] for k in ("cf_id", "binding")} for cf in report["critical_features"]],
            "pending_user_count": report["pending_user_count"],
            "note": "deterministic checks only (no agent review); items pending the user are not your work. "
                    "issue_id is rule + feature type + location snapped to 1 mm, so an issue whose feature moved "
                    "can show as resolved + NEW.",
        }))

    def estimate_cost(self, material: str, use_draft=False, changes=None) -> ToolResult:
        try:
            predict = _cost_model()
        except ImportError as err:
            raise ToolError(f"cost model unavailable: {err}") from None
        s = self.shape(use_draft, changes)
        try:
            out = predict(s.copy(), material, model="rule")
        except Exception as err:  # noqa: BLE001 - the cost model raises plain exceptions for unknown materials etc.
            raise ToolError(f"cost model failed: {err}") from None
        keep = ("currency", "total_cost", "total_cost_usd", "total_time_min", "steps")
        return ToolResult(_json({k: out[k] for k in keep if k in out}) +
                          "\nnote: the v1 cost model prices handling and removed volume; corner radii, wall "
                          "thickness and reach barely move it (docs/cost-model.md).")


def _cost_model():
    import sys

    root = Path(__file__).resolve().parents[3] / "cost-model"
    if not root.is_dir():
        raise ImportError(f"{root} not found")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from predict import predict

    return predict
