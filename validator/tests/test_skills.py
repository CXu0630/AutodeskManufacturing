"""Skills follow the Agent Skills format and stay portable; the validator guard hook and the generator stub."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from cnc_dfm import cli

ROOT = Path(__file__).resolve().parents[1]  # validator/
REPO = ROOT.parent
SKILLS = sorted((REPO / ".claude" / "skills").iterdir())
CC_ONLY = re.compile(
    r"\b(subagent|slash command|Bash tool|Read tool|Write tool|Task tool|Agent tool)\b|\.claude/|/dfm-validate"
)
sys.path.insert(0, str(ROOT / "tools"))
import generator_stub


def _cli_commands():
    sub = next(a for a in cli.build_parser()._actions if a.choices and a.dest == "cmd")
    return set(sub.choices)


def _frontmatter(text):
    _, fm, body = text.split("---", 2)
    return dict(re.findall(r"^([\w-]+): (.+)$", fm, re.MULTILINE)), body


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_skill_format_and_portability(skill):
    text = (skill / "SKILL.md").read_text()
    fm, body = _frontmatter(text)
    assert set(fm) == {"name", "description"}  # portable frontmatter only
    assert (
        fm["name"] == skill.name
        and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", fm["name"])
        and len(fm["name"]) <= 64
    )
    assert 1 <= len(fm["description"]) <= 1024
    assert len(text.splitlines()) < 500
    assert not CC_ONLY.findall(body), CC_ONLY.findall(body)
    commands = _cli_commands()
    for sub in re.findall(r"`cnc-dfm (\w[\w-]*)", body):
        assert sub in commands, f"{skill.name} mentions unknown command cnc-dfm {sub}"
    for script in re.findall(r"python (scripts/[\w./-]+\.py)", body):
        assert (skill / script).exists(), f"{skill.name}: {script} missing"


def test_six_skills():
    assert [s.name for s in SKILLS] == sorted(["cnc-dfm-validate", "cadquery-geometry-probe", "cnc-dfm-rules",
                                               "cnc-dfm-review", "cnc-dfm-report", "cnc-dfm-fix-brief"])  # fmt: skip


def _guard(tool, **tool_input):
    event = json.dumps({"tool_name": tool, "tool_input": tool_input})
    return subprocess.run([sys.executable, str(ROOT / "tools/hooks/validator_guard.py")], input=event, text=True,
                          capture_output=True, cwd=REPO, check=False).returncode  # fmt: skip


@pytest.mark.parametrize("command,code", [
    ("cnc-dfm report --request r.yaml", 0),
    (".venv/bin/cnc-dfm run --request r.yaml", 0),
    ("python .claude/skills/cnc-dfm-review/scripts/cross_check.py bbox --request r.yaml", 0),
    ("rm -rf fixtures", 2),
    ("cnc-dfm run --request r.yaml && rm x", 2),
    ("cnc-dfm report --request r.yaml > /tmp/x", 2),
    ('python -c "import os"', 2),
    ("python /tmp/cnc-dfm-x/scripts/evil.py", 2),
])  # fmt: skip
def test_guard_bash(command, code):
    assert _guard("Bash", command=command) == code


@pytest.mark.parametrize("path,code", [("validator/runs/x/iter-1/review.json", 0),
                                       ("validator/fixtures/models/sensor_plate.py", 2), ("runs/x.json", 2),
                                       ("../outside.txt", 2), ("validator/rules/cnc_milling_rules.yaml", 2)])  # fmt: skip
def test_guard_writes(path, code):
    assert _guard("Write", file_path=path) == code
    assert _guard("Edit", file_path=path) == code


def test_agent_and_command_wiring():
    agent = (REPO / ".claude/agents/dfm-validator.md").read_text()
    for skill in (
        "cnc-dfm-validate",
        "cadquery-geometry-probe",
        "cnc-dfm-rules",
        "cnc-dfm-review",
        "cnc-dfm-report",
    ):
        assert f"- {skill}" in agent
    assert "validator_guard.py" in agent and "PreToolUse" in agent
    assert "cnc-dfm-fix-brief" in (REPO / ".claude/agents/cad-generator-stub.md").read_text()
    cmd = (REPO / ".claude/commands/dfm-validate.md").read_text()
    for stop in (
        "pass_with_advisories",
        "blocked_on_user",
        "critical_regressions",
        "no_progress",
        "max_iterations",
    ):
        assert stop in cmd


BRIEF = {"constraints": {"locked_features": [{"model_parameters": ["dowel_d", "dowel_depth"]}]}}
REQ = {"request_id": "r", "iteration": 1, "model": {"path": "m.py", "parameters": {"a": 1}}}


def test_generator_stub_applies_script_and_respects_locks():
    out = generator_stub.next_request(REQ, BRIEF, {"iterations": {2: {"parameters": {"corner_r": 1.6}}}})
    assert out["iteration"] == 2 and out["model"]["parameters"] == {"a": 1, "corner_r": 1.6}
    assert out["previous_report"] == str(Path("runs/r/iter-1/report.json"))
    with pytest.raises(SystemExit, match="locked"):
        generator_stub.next_request(REQ, BRIEF, {"iterations": {2: {"parameters": {"dowel_depth": 20}}}})
    forced = generator_stub.next_request(
        REQ, BRIEF, {"iterations": {2: {"parameters": {"dowel_depth": 20}}}, "force_locked": True}
    )
    assert forced["model"]["parameters"]["dowel_depth"] == 20
    with pytest.raises(SystemExit, match="no scripted change"):
        generator_stub.next_request(REQ, BRIEF, {"iterations": {}})
