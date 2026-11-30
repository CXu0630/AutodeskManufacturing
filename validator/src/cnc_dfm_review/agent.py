"""Review agent: follows .claude/skills/cnc-dfm-review/SKILL.md with tools that run here, returns review.json.

Claude decides the `review` results and may override pass/fail with evidence. Cross-checks are recorded only from
the cross_check tool's own output, so the review can't state a measurement it didn't make. Credentials: the SDK's
usual chain (ANTHROPIC_API_KEY, or `ant auth login`).
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import anthropic
import jsonschema

from cnc_dfm import contracts

MODEL = "claude-opus-5-5"
SKILL_DIR = Path(__file__).resolve().parents[3] / ".claude" / "skills" / "cnc-dfm-review"
SUBMIT = "submit_review"
LISTED = {"fail", "review", "advisory", "not_evaluated"}   # results shown to the model; pass/n.a. are only counted


class ReviewError(RuntimeError):
    """No valid review (credentials, API error, refusal, or no valid submission in time)."""


def _cross_check_module():
    spec = importlib.util.spec_from_file_location("cross_check", SKILL_DIR / "scripts" / "cross_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_EVIDENCE = {"type": "array", "minItems": 1, "items": {
    "type": "object", "additionalProperties": False, "required": ["kind", "detail"],
    "properties": {"kind": {"enum": ["measurement", "cross_check", "model_source", "ruleset", "request",
                                     "user_input"]},
                   "detail": {"type": "string"}, "value": {"type": ["number", "string", "boolean", "null"]}}}}
_FID = {"type": ["string", "null"]}
TOOLS = [
    {"name": "cross_check",
     "description": "Re-measure one quantity by a different method than the recognizers and record it as a "
                    "cross-check. bbox: optimal B-rep box vs the probe's. thickness: ray casts both ways along the "
                    "feature axis (walls). depth: one ray from the feature's entry (holes, pockets). Returns the "
                    "cross_checks[] record, including agree.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["method"],
                      "properties": {"method": {"enum": ["bbox", "thickness", "depth"]}, "feature_id": _FID,
                                     "quantity": {"type": ["string", "null"],
                                                  "description": "Feature parameter to compare, e.g. "
                                                                 "wall_thickness, hole_depth, pocket_depth"}}}},
    {"name": "model_parameters",
     "description": "The model's parameter values read from its source without running it (entrypoint defaults "
                    "and literal module assignments, then request overrides). Compare them yourself.",
     "input_schema": {"type": "object", "additionalProperties": False, "properties": {}}},
    {"name": SUBMIT,
     "description": "Submit the review once, after your cross-checks: one decision per review result and per "
                    "manual / review-only rule, and any overrides. Cross-checks are taken from your cross_check "
                    "calls. If it is rejected you get the reasons and can submit again.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["decisions", "overrides"],
                      "properties": {
                          "decisions": {"type": "array", "items": {
                              "type": "object", "additionalProperties": False,
                              "required": ["rule_id", "feature_id", "decision", "rationale", "evidence",
                                           "user_question"],
                              "properties": {"rule_id": {"type": "string"}, "feature_id": _FID,
                                             "decision": {"enum": ["pass", "fail", "needs_user"]},
                                             "rationale": {"type": "string"}, "evidence": _EVIDENCE,
                                             "user_question": {"type": ["string", "null"]}}}},
                          "overrides": {"type": "array", "items": {
                              "type": "object", "additionalProperties": False,
                              "required": ["rule_id", "feature_id", "from", "to", "reason", "evidence"],
                              "properties": {"rule_id": {"type": "string"}, "feature_id": _FID,
                                             "from": {"enum": ["pass", "fail"]},
                                             "to": {"enum": ["pass", "fail", "review", "not_evaluated"]},
                                             "reason": {"type": "string"}, "evidence": _EVIDENCE}}}}}},
]
_SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}
CLAUDE_TOOLS = [{**t, "eager_input_streaming": True} for t in TOOLS]

SYSTEM = """You are the judgment step of a CNC design-for-manufacturability validator. A deterministic script \
has recognized the part's features and evaluated the milling ruleset. You check its numbers by independent \
means and decide what it could not, following your team's procedure below. You have tools instead of the \
commands the procedure names: cross_check replaces `cross_check.py bbox|thickness|depth`, model_parameters \
replaces `cross_check.py params`, and submit_review writes and validates review.json. You never suggest how to \
fix the part.

"""


def _skill() -> str:
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    return text.split("---", 2)[2].strip() if text.startswith("---") else text


def _briefing(req: dict, inv: dict, results: dict, source: str) -> str:
    listed = [r for r in results["results"] if r["status"] in LISTED]
    feats = [{k: f.get(k) for k in ("feature_id", "type", "subtype", "location", "parameters", "confidence",
                                    "uncertainty_mm", "critical_feature_id")}
             for f in inv["features"] if f["type"] != "machined_surface"]
    return "\n\n".join([
        f"Request {req['request_id']}, iteration {req['iteration']}. Context: {json.dumps(req['context'])}",
        "Critical features: " + json.dumps(req.get("critical_features", [])),
        "Model source:\n" + source,
        "Part: " + json.dumps({k: inv["part"].get(k) for k in ("bbox_mm", "volume_mm3", "setups")}),
        "Bindings: " + json.dumps(inv.get("bindings", [])),
        f"Features ({len(feats)}, machined surfaces omitted): " + json.dumps(feats),
        f"Results that are not pass or not_applicable ({len(listed)} of {len(results['results'])}): "
        + json.dumps(listed),
        "Make your cross-checks, then call submit_review.",
    ])


class _Session:
    def __init__(self, req, ctx, inv):
        self.req, self.ctx, self.inv = req, ctx, inv
        self.cc = _cross_check_module()
        self.cross_checks: list[dict] = []

    def run(self, name: str, args) -> tuple[str, bool, dict | None]:
        """(text, is_error, review or None). Never raises for a bad call: errors go back to the model."""
        try:
            if name not in _SCHEMAS:
                return f"unknown tool {name}", True, None
            jsonschema.validate(args, _SCHEMAS[name])
            if name == "model_parameters":
                return json.dumps(self.cc.params(self.req)), False, None
            if name == "cross_check":
                if args["method"] == "bbox":
                    rec = self.cc.bbox(self.req, self.ctx, self.inv)
                else:
                    if not args.get("feature_id"):
                        return "feature_id is required for thickness and depth", True, None
                    fn = self.cc.thickness if args["method"] == "thickness" else self.cc.depth
                    rec = fn(self.req, self.ctx, self.inv, args["feature_id"], args.get("quantity"))
                if rec not in self.cross_checks:
                    self.cross_checks.append(rec)
                return json.dumps(rec), False, None
            return self._submit(args)
        except jsonschema.ValidationError as err:
            return f"invalid input: {err.message}", True, None
        except (self.cc.CrossCheckError, KeyError) as err:
            return f"cross-check not possible: {err}", True, None
        except Exception as err:  # noqa: BLE001 - one failed measurement should not end the review
            return f"tool failed: {type(err).__name__}: {err}", True, None

    def _submit(self, args) -> tuple[str, bool, dict | None]:
        methods = {c["method"] for c in self.cross_checks}
        if len(self.cross_checks) < 2 or len(methods) < 2:
            return (f"rejected: need at least 2 cross-checks by 2 different methods; you have "
                    f"{len(self.cross_checks)} using {sorted(methods)}"), True, None
        doc = {"schema": "review/1", "request_id": self.req["request_id"], "iteration": self.req["iteration"],
               "decisions": args["decisions"], "overrides": args["overrides"], "cross_checks": self.cross_checks}
        try:
            contracts.validate(doc, "review", "review")
        except contracts.ContractError as err:
            return f"rejected: {err}", True, None
        return "accepted", False, doc


def review(req: dict, ctx, inv: dict, results: dict, client=None, model: str = MODEL, effort: str = "high",
           max_turns: int = 30, log: Path | None = None) -> dict:
    """review.json for one iteration (schemas/review.schema.json), validated."""
    s = _Session(req, ctx, inv)
    client = client or anthropic.Anthropic()
    source = Path(req["model"]["path"]).read_text(encoding="utf-8")
    messages = [{"role": "user", "content": _briefing(req, inv, results, source)}]
    system = [{"type": "text", "text": SYSTEM + _skill()}]
    nudges = 0
    for turn in range(1, max_turns + 1):
        try:
            with client.beta.messages.stream(
                model=model, max_tokens=64000, system=system, tools=CLAUDE_TOOLS, messages=messages,
                output_config={"effort": effort}, cache_control={"type": "ephemeral"},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.AuthenticationError as err:
            raise ReviewError(f"Anthropic credentials rejected: {err}") from err
        except TypeError as err:  # the SDK raises this when no credential is configured at all
            if "authentication" not in str(err):
                raise
            raise ReviewError("no Anthropic credentials: set ANTHROPIC_API_KEY, or run `ant auth login`") from err
        except anthropic.APIStatusError as err:  # the SDK has already retried 429 / 5xx
            raise ReviewError(f"Anthropic API error {err.status_code}: {err.message}") from err
        except anthropic.APIConnectionError as err:
            raise ReviewError(f"cannot reach the Anthropic API: {err}") from err
        _log(log, {"turn": turn, "stop_reason": msg.stop_reason,
                   "text": [b.text for b in msg.content if b.type == "text"]})
        if msg.stop_reason == "refusal":
            raise ReviewError(f"model declined: {getattr(msg.stop_details, 'category', None)}")
        if msg.stop_reason == "max_tokens":
            raise ReviewError("response hit max_tokens; a tool call may be truncated")
        messages.append({"role": "assistant", "content": msg.content})
        if msg.stop_reason == "pause_turn":
            continue
        calls = [b for b in msg.content if b.type == "tool_use"]
        if not calls:
            nudges += 1
            if nudges > 2:
                raise ReviewError(f"model stopped without calling {SUBMIT}")
            messages.append({"role": "user", "content": f"Finish by calling {SUBMIT}."})
            continue
        results_out, done = [], None
        for call in calls:
            text, is_error, doc = s.run(call.name, call.input)
            _log(log, {"tool": call.name, "input": call.input, "error": is_error, "result": text[:4000]})
            done = done or doc
            results_out.append({"type": "tool_result", "tool_use_id": call.id, "is_error": is_error,
                                "content": text})
        if done is not None:
            return done
        messages.append({"role": "user", "content": results_out})
    raise ReviewError(f"no accepted review within {max_turns} turns")


def _log(path: Path | None, record: dict) -> None:
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")
