"""PreToolUse hook for the dfm-validator subagent: read-only on models, writes only under validator/runs/.

Reads the hook JSON on stdin; exit 2 blocks the call (the reason on stderr goes back to the agent).
Relative paths resolve against the working directory (the repo root in Claude Code).
Allowed: Write/Edit under validator/runs/; Bash running `cnc-dfm …`, or Python on a script inside a cnc-dfm skill's
scripts/ folder, with no shell chaining or redirection. Standard library only.
"""

import json
import re
import shlex
import sys
from pathlib import Path

VALIDATOR = Path(__file__).resolve().parents[2]
REPO = VALIDATOR.parent
CHAINING = re.compile(r"[;&|<>`$]|\n")


def blocked(reason):
    print(f"dfm-validator guard: {reason}", file=sys.stderr)
    sys.exit(2)


def check_write(path):
    target = Path(path).resolve()  # relative to the working directory
    try:
        target.relative_to(VALIDATOR / "runs")
    except ValueError:
        blocked(f"writes are allowed only under validator/runs/, not {path}")


def check_bash(command):
    if CHAINING.search(command):
        blocked("no shell chaining, pipes, redirection or substitution; run one command at a time")
    try:
        argv = shlex.split(command)
    except ValueError as err:
        blocked(f"cannot parse command: {err}")
    if not argv:
        blocked("empty command")
    exe = Path(argv[0]).name
    if exe in ("cnc-dfm", "cnc-dfm.exe"):
        return
    if exe.startswith("python") and len(argv) >= 2:
        script = Path(argv[2] if argv[1] == "-I" and len(argv) > 2 else argv[1])
        script = script.resolve()
        skills = (REPO / ".claude" / "skills").resolve()
        if script.suffix == ".py" and script.parent.name == "scripts" and skills in script.parents:
            return
    blocked(f"only `cnc-dfm …` and the validator skills' scripts may run, not: {command}")


def main():
    event = json.load(sys.stdin)
    tool, args = event.get("tool_name", ""), event.get("tool_input", {})
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        check_write(args.get("file_path") or args.get("notebook_path") or "")
    elif tool == "Bash":
        check_bash(args.get("command", ""))
    sys.exit(0)


if __name__ == "__main__":
    main()
