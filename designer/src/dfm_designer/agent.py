"""Provider-neutral core of the LLM designer: tools, prompts, tool execution, submission and logging.

The model inspects the part (2D projections, sections, ray measurements, the validator's feature list), tries
candidates against the validator's deterministic checks, and calls submit_proposal. The guard then decides; a
rejected submission goes back to the model as an error. Each provider module (claude_proposer.py,
openai_proposer.py) only runs the request loop and converts tool calls and results to its API's format.
The tools run in this process because they need local CadQuery, the validator and the cost model.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema

from . import guard
from .brief import WorkList
from .proposal import Alternative, Change, CodeEdit, Proposal
from .workspace import ToolError, ToolResult, Workspace, numbered

SKILL = Path(__file__).resolve().parents[3] / ".claude" / "skills" / "cnc-dfm-fix-brief" / "SKILL.md"
SUBMIT = "submit_proposal"
FIRST_VIEWS = ["top", "front", "right", "iso"]


class ProposerError(RuntimeError):
    """The model could not produce a proposal (refusal, truncation, API error, or no submission in time)."""


# --- tool definitions ----------------------------------------------------------------------------------------

_VALUE = {"type": ["number", "string", "boolean"]}
_VEC3 = {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
_CANDIDATE = {
    "use_draft": {"type": "boolean", "description": "Build from the draft source (your edits) instead of the original."},
    "changes": {"type": "object", "additionalProperties": _VALUE,
                "description": "Parameter values to try, e.g. {\"corner_r\": 1.6}. Omit for the current part."},
}
_STRS = {"type": "array", "items": {"type": "string"}}
_CHANGE = {
    "type": "object",
    "properties": {
        "parameter": {"type": "string"},
        "old": {"type": ["number", "string", "boolean", "null"],
                "description": "Current effective value; null for a parameter your code edit introduces."},
        "new": _VALUE,
        "issue_ids": {**_STRS, "description": "Brief issue_ids this change resolves (at least one)."},
        "reason": {"type": "string"},
        "protects": {**_STRS, "description": "Related rules, margins or locked features this value respects."},
    },
    "required": ["parameter", "old", "new", "issue_ids", "reason", "protects"],
    "additionalProperties": False,
}


def _tool(name, description, properties, required=()):
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": properties, "required": list(required),
                             "additionalProperties": False}}


TOOLS = [
    _tool("view_source", "Show the original or draft model source with line numbers.", {"use_draft": _CANDIDATE["use_draft"]}),
    _tool("edit_source",
          "Edit the draft source: replace old_str (must occur exactly once) with new_str. Use only for fixes no "
          "parameter can express; keep edits minimal and keep the entrypoint signature and locked parameters.",
          {"old_str": {"type": "string"}, "new_str": {"type": "string"}}, ["old_str", "new_str"]),
    _tool("reset_source", "Discard all draft edits.", {}),
    _tool("build_part", "Build a candidate; returns validity, volume and bounding box.", _CANDIDATE),
    _tool("render_views",
          "Draw a candidate as 2D projections in one image: orthographic views have world-coordinate mm axes, "
          "visible edges solid, hidden edges dashed, and deeper surfaces darker; iso views are pictorial. Issue "
          "locations are marked with their rule id unless mark_issues is false.",
          {"views": {"type": "array", "minItems": 1, "maxItems": 4,
                     "items": {"enum": ["top", "bottom", "front", "back", "right", "left", "iso", "iso_back"]}},
           **_CANDIDATE, "mark_issues": {"type": "boolean"},
           "markers": {"type": "array", "items": {"type": "object", "properties": {
               "label": {"type": "string"}, "point_mm": _VEC3}, "required": ["label", "point_mm"],
               "additionalProperties": False}}},
          ["views"]),
    _tool("section_view",
          "Cut a candidate with planes <axis> = offset (1-4 offsets) and draw the cut faces with mm axes; returns "
          "the section areas. Best for wall and floor thickness, hole depth and pocket profiles.",
          {"axis": {"enum": ["x", "y", "z"]}, "offsets": {"type": "array", "items": {"type": "number"},
                                                          "minItems": 1, "maxItems": 4},
           **_CANDIDATE, "mark_issues": {"type": "boolean"}},
          ["axis", "offsets"]),
    _tool("measure_line",
          "Exact material segments along the infinite line through point_mm in direction: each solid stretch "
          "with its end points and length. Measures wall, web and floor thickness or hole depth to 1e-4 mm.",
          {"point_mm": _VEC3, "direction": _VEC3, **_CANDIDATE}, ["point_mm", "direction"]),
    _tool("inspect_features",
          "The validator's recognized features for a candidate (holes, pockets, corners, walls...) with measured "
          "parameters, locations, access directions, adjacency and critical-feature bindings.",
          {**_CANDIDATE, "types": {**_STRS, "description": "Only these feature types; omit for all except "
                                                           "machined_surface."}}),
    _tool("evaluate_candidate",
          "Run the validator's deterministic checks on a candidate and compare with the current brief: verdict, "
          "every remaining issue (marked persisting or NEW), resolved issue ids, and critical regressions. Run "
          "this on your final candidate before submitting.",
          _CANDIDATE),
    _tool("estimate_cost",
          "Unit cost and time from the team's rule-based cost model, for comparing alternatives. material: a shop "
          "profile material name, or 'aluminium' / 'steel'.",
          {"material": {"type": "string"}, **_CANDIDATE}, ["material"]),
    _tool(SUBMIT,
          "Submit your final proposal. Parameter changes are applied to the draft source if code_edit is given, "
          "otherwise to the original. code_edit (or null) submits the current draft source as the edit. The "
          "proposal is checked by a guard; if it is rejected you get the reasons and can submit again.",
          {"changes": {"type": "array", "items": _CHANGE},
           "code_edit": {"type": ["object", "null"], "properties": {
               "issue_ids": _STRS, "reason": {"type": "string"}, "protects": _STRS},
               "required": ["issue_ids", "reason", "protects"], "additionalProperties": False},
           "tradeoffs": {**_STRS, "description": "What the changes cost, and which preference won where they conflicted."},
           "alternatives": {"type": "array", "maxItems": 2, "items": {"type": "object", "properties": {
               "summary": {"type": "string"}, "changes": {"type": "array", "items": _CHANGE},
               "why_not": {"type": "string"}}, "required": ["summary", "changes", "why_not"],
               "additionalProperties": False}},
           "assumptions": _STRS,
           "unresolved": {**_STRS, "description": "'<issue_id>: <why left alone>' for each issue not addressed."}},
          ["changes", "code_edit", "tradeoffs", "alternatives", "assumptions", "unresolved"]),
]
_SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}


# --- prompts -------------------------------------------------------------------------------------------------

SYSTEM = """You are the designer agent in a CNC design-for-manufacturability loop. A validator has checked a \
CadQuery part against a milling ruleset and written a brief: what is wrong and why, never how to fix it. You \
decide the fix: the smallest change to the part that clears the issues while keeping what the designer needs.

How you work:
- Look before you change. Render the part and cut sections through the flagged features until you know which \
parameter or line of code drives each one. Brief issues often have an empty model_parameters_hint; the source, \
the issue locator and measure_line tell you.
- Prefer parameter changes. Edit the source only when no parameter can express the fix, and keep the edit minimal.
- Check each related_rules margin before moving a parameter; a fix that thins a neighbouring wall trades one issue \
for another. Aim for preferred_value where you can, not just the limit.
- Try candidates with evaluate_candidate, read what is resolved, persisting and NEW, and iterate. Submit only a \
candidate you have evaluated. If issues pull a parameter in opposite directions, choose using the designer's \
priorities and say so in tradeoffs, or leave the issue unresolved with the reason.
- Every change cites the brief issue_ids it resolves. Locked parameters and critical features are never yours to \
change; items pending the user are context only.
- Finish by calling submit_proposal once you are done. Keep reasons short and concrete (values, margins, rule ids).

The generator-side procedure your team wrote for acting on a brief follows. Its "Request re-validation" section \
is handled for you by submit_proposal.

"""


def _skill_text() -> str:
    text = SKILL.read_text(encoding="utf-8") if SKILL.exists() else ""
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    return text.strip()


def _compact_issue(i: dict) -> dict:
    rule = {k: v for k, v in i["rule"].items() if k != "provenance"}
    rule["assumption"] = i["rule"]["provenance"].get("assumption")
    return {**i, "rule": rule}


def briefing(request: dict, work: WorkList, brief: dict, ws: Workspace, notes: str | None) -> str:
    ctx = request.get("context", {})
    parts = [
        (f"Request {request['request_id']}, iteration {request['iteration']}. "
        f"Material {json.dumps(ctx.get('material'))}; machine {json.dumps(ctx.get('machine'))}."),
        f"Designer's notes and priorities: {notes.strip() if notes else 'none given'}",
        (f"Model {request['model']['path']}, entrypoint {ws.entrypoint}(). Current parameter values "
        f"(defaults with the request's overrides): {json.dumps(ws.parameters)}"),
        f"Locked model parameters (never change): {sorted(work.locked_parameters)}",
        "Source:\n" + numbered(ws.original),
        "Constraints:\n" + json.dumps(brief["constraints"], indent=1),
        f"Issues ({len(work.issues)}, most severe first):\n" + json.dumps([_compact_issue(i) for i in work.issues]),
        "Advisories (apply only if free and safe):\n" + json.dumps(work.advisories),
        "Pending the user (context only, never act on these):\n" + "\n".join(
            f"- {s}" for s in brief.get("pending_user", {}).get("summary", [])),
        f"Acceptance: {json.dumps(brief.get('acceptance', []))}",
        "The current part is rendered below with the issue locations marked.",
    ]
    return "\n\n".join(parts)




def system_prompt() -> str:
    return SYSTEM + _skill_text()


@dataclass
class Outcome:
    """One executed tool call."""

    text: str
    images: list[bytes] = field(default_factory=list)
    is_error: bool = False
    proposal: Proposal | None = None


class AgentBase:
    """Shared state and tool execution. Subclasses implement propose() with their provider's loop."""

    usage_keys: tuple[str, ...] = ()

    def __init__(self, client=None, model: str | None = None, effort: str = "high", max_turns: int = 40,
                 notes: str | None = None, log_dir: Path | None = None, brief: dict | None = None,
                 runs_dir: Path = Path("runs")):
        self.client = client
        self.model = model
        self.effort = effort
        self.max_turns = max_turns
        self.notes = notes
        self.log_dir = Path(log_dir) if log_dir else None
        self.brief = brief
        self.runs_dir = Path(runs_dir)  # holds runs/<id>/iter-<n>/report.json, the iteration being answered
        self.usage = dict.fromkeys(self.usage_keys, 0)
        self.calls = 0  # API responses in this run; usage is summed over them

    def start(self, request: dict, work: WorkList, parameters: dict, model_source: str) -> tuple[Workspace, str, bytes]:
        """Workspace, briefing text and the first render."""
        if self.brief is None:
            raise ProposerError("the LLM proposer needs the raw brief (pass brief=...)")
        ws = Workspace(request, work, model_source, parameters, self.runs_dir)
        first = ws.render_views(FIRST_VIEWS)
        self._log({"event": "start", "provider": type(self).__name__, "model": self.model, "effort": self.effort},
                  first.images)
        return ws, briefing(request, work, self.brief, ws, self.notes), first.images[0]

    def run_tool(self, ws: Workspace, request, work, parameters, name: str, args) -> Outcome:
        """Validate and execute one tool call. Never raises for a bad call: errors go back to the model."""
        t0 = time.time()
        out = Outcome("")
        try:
            if name not in _SCHEMAS:
                raise KeyError(name)
            if not isinstance(args, dict):
                raise jsonschema.ValidationError("arguments must be a JSON object")
            jsonschema.validate(args, _SCHEMAS[name])
            if name == SUBMIT:
                out.proposal = self._submission(ws, request, work, parameters, args)
                result = ToolResult("accepted")
            else:
                result = getattr(ws, name)(**args)
            out.text, out.images = result.text, result.images
        except jsonschema.ValidationError as err:
            out.text, out.is_error = f"invalid input: {err.message}", True
        except (ToolError, guard.GuardError) as err:
            out.text, out.is_error = str(err), True
        except KeyError:
            out.text, out.is_error = f"unknown tool {name}", True
        except Exception as err:  # noqa: BLE001 - a geometry kernel failure on one candidate should not end the session
            out.text, out.is_error = f"tool failed: {type(err).__name__}: {err}", True
        self._log({"event": "tool", "name": name, "input": args, "error": out.is_error, "result": out.text[:4000],
                   "seconds": round(time.time() - t0, 2)}, out.images)
        return out

    def _submission(self, ws: Workspace, request, work, parameters, args) -> Proposal:
        def change(c):
            return Change(c["parameter"], c["old"], c["new"], c["issue_ids"], c["reason"], c["protects"])

        edit = None
        if args["code_edit"] is not None:
            if ws.draft == ws.original:
                raise ToolError("code_edit given but the draft source has no edits")
            e = args["code_edit"]
            edit = CodeEdit(ws.draft, e["issue_ids"], e["reason"], e["protects"])
        prop = Proposal(
            request_id=request["request_id"], iteration=request["iteration"],
            changes=[change(c) for c in args["changes"]], code_edit=edit,
            tradeoffs=args["tradeoffs"], assumptions=args["assumptions"], unresolved=args["unresolved"],
            alternatives=[Alternative(a["summary"], [change(c) for c in a["changes"]], a["why_not"])
                          for a in args["alternatives"]],
        )
        guard.check(prop, work, parameters, ws.original, ws.entrypoint)
        if not prop.empty:
            ws.build_part(use_draft=edit is not None, changes=prop.parameters)  # must build, or ToolError
        return prop

    # --- bookkeeping -------------------------------------------------------------------------------------------

    def _count(self, **amounts) -> None:
        self.calls += 1
        for k, v in amounts.items():
            self.usage[k] = self.usage.get(k, 0) + (v or 0)

    def _log(self, record: dict, images=()) -> None:
        if not self.log_dir:
            return
        self.log_dir.mkdir(parents=True, exist_ok=True)
        names = []
        for png in images:
            n = len(list(self.log_dir.glob("view-*.png"))) + 1
            (self.log_dir / f"view-{n:03d}.png").write_bytes(png)
            names.append(f"view-{n:03d}.png")
        if names:
            record["images"] = names
        with open(self.log_dir / "log.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")
