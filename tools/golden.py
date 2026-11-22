"""Golden runs: each case in fixtures/golden/<case>/ is run end to end and its outputs byte-compared.

  python tools/golden.py [--update] [CASE ...]

A case has request.yaml (iteration 1); optionally review.json (the recorded agent review for iteration 1, copied
into the run before the report) and generator.yaml (scripted changes for tools/generator_stub.py, one per later
iteration). Expected outputs: expected/iter-<n>/{results.json, brief.json, diff.json}. Run from the repo root.
"""

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "fixtures" / "golden"
COMPARED = ("results.json", "brief.json", "diff.json")
sys.path.insert(0, str(ROOT / "tools"))


def run_case(case: Path) -> dict[int, Path]:
    """Run every iteration of a case; returns {iteration: run dir}."""
    import generator_stub

    from cnc_dfm import cli, contracts

    request = case / "request.yaml"
    req = contracts.load(request)
    shutil.rmtree(Path("runs") / req["request_id"], ignore_errors=True)
    script = contracts.load(case / "generator.yaml") if (case / "generator.yaml").exists() else {}
    last = max([1, *(script.get("iterations") or {})])
    dirs = {}
    for n in range(1, last + 1):
        out = Path("runs") / req["request_id"] / f"iter-{n}"
        if cli.main(["run", "--request", str(request)]) != 0:
            raise RuntimeError(f"{case.name} iteration {n}: run failed")
        review = case / ("review.json" if n == 1 else f"review.iter-{n}.json")
        if review.exists():
            shutil.copy(review, out / "review.json")
        if cli.main(["report", "--request", str(request)]) != 0:
            raise RuntimeError(f"{case.name} iteration {n}: report failed")
        dirs[n] = out
        if n < last:
            nxt = out.parent / f"iter-{n + 1}" / "request.yaml"
            nxt.parent.mkdir(parents=True, exist_ok=True)
            generator_stub.main(
                ["--request", str(request), "--script", str(case / "generator.yaml"), "--out", str(nxt)]
            )
            request = nxt
    return dirs


def compare(case: Path, dirs, update=False) -> list[str]:
    problems = []
    for n, out in dirs.items():
        for name in COMPARED:
            got, want = out / name, case / "expected" / f"iter-{n}" / name
            if not got.exists():
                continue
            if update:
                want.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(got, want)
            elif not want.exists() or want.read_bytes() != got.read_bytes():
                problems.append(f"{case.name} iter-{n}/{name} differs from expected")
    return problems


def cases(names=()):
    found = sorted(p for p in GOLDEN.iterdir() if (p / "request.yaml").exists())
    return [c for c in found if not names or c.name in names]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--update", action="store_true", help="overwrite the expected outputs")
    p.add_argument("case", nargs="*")
    args = p.parse_args(argv)
    problems = []
    for case in cases(args.case):
        problems += compare(case, run_case(case), args.update)
    for line in problems:
        print(line, file=sys.stderr)
    print(f"{len(cases(args.case))} golden cases, {len(problems)} differences")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
