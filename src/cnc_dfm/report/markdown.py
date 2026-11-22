"""report.md: verdict first, then what needs fixing, what needs the user, and what was not checked. No raw JSON."""

VERDICT = {
    "pass": "Pass",
    "pass_with_advisories": "Pass, with advisories",
    "changes_required": "Changes required",
    "blocked_on_user": "Blocked on your decisions",
}
KIND_ORDER = [
    "conflict",
    "binding",
    "drawing",
    "missing_input",
    "review",
    "model_note",
    "unrecognized",
    "manual",
]


def _fmt(v):
    if isinstance(v, float):
        return f"{v:g}"
    if isinstance(v, list):
        return (
            " × ".join(_fmt(x) for x in v)
            if all(isinstance(x, (int, float)) for x in v)
            else ", ".join(map(str, v))
        )
    return "—" if v is None else str(v)


def _where(issue):
    f = issue["feature"]
    if f["locator"]:
        p = f["locator"]["point_mm"]
        return f"{f['type']} at ({', '.join(_fmt(x) for x in p)})"
    return "whole part"


def _cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def _since(r):
    d = r["diff"] or {}
    if d.get("critical_regressions"):
        return "; **a locked critical feature changed since the last iteration**."
    if d.get("new"):
        return f"; {len(d['new'])} new issue(s) since the last iteration."
    return "."


def render(r: dict) -> str:
    sev = {s: [i for i in r["issues"] if i["severity"] == s] for s in ("blocking", "major", "minor")}
    assumptions = [u for u in r["user_items"] if u["kind"] == "assumption"]
    decisions = sorted(
        (u for u in r["user_items"] if u["kind"] != "assumption"),
        key=lambda u: (KIND_ORDER.index(u["kind"]) if u["kind"] in KIND_ORDER else 99, int(u["item_id"][2:])),
    )
    ctx = r["context"]
    out = [
        f"# DFM report: {r['request_id']}, iteration {r['iteration']}",
        "",
        f"**Verdict: {VERDICT[r['verdict']]}.** {len(sev['blocking'])} blocking, {len(sev['major'])} major, "
        f"{len(sev['minor'])} minor issues; {r['pending_user_count']} item(s) need your decision" + _since(r),
        "",
        f"Model `{r['model']['path']}` · {ctx['material'].get('class')} {ctx['material'].get('detail') or ''}".rstrip()
        + f" · {ctx['machine'].get('config')} {ctx['machine'].get('name') or ''}".rstrip(),
        "",
    ]
    out += ["## Issues to fix", ""]
    top = sev["blocking"] + sev["major"]
    if top:
        out += [
            "| Severity | Rule | Where | Measured | Required | Why |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for i in top:
            c = i["check"]
            req = f"{c['operator'] or ''} {_fmt(c['required'])}".strip()
            if c["preferred_value"] is not None:
                req += f" (preferred {_fmt(c['preferred_value'])})"
            cf = f" ({i['touches_critical_feature']})" if i["touches_critical_feature"] else ""
            out.append(
                f"| {i['severity']} | {i['rule']['id']} | {_cell(_where(i))}{cf} | {_cell(_fmt(c['measured']))} "
                f"| {_cell(req)} | {_cell(i['rule']['rationale'])} |"
            )
    else:
        out.append("No blocking or major issues.")
    if sev["minor"]:
        counts = {}
        for i in sev["minor"]:
            counts[i["rule"]["id"]] = counts.get(i["rule"]["id"], 0) + 1
        out += [
            "",
            "Minor (cost and best practice): "
            + ", ".join(f"{k} ×{v}" if v > 1 else k for k, v in counts.items())
            + ".",
        ]
    out += ["", "## Critical features", ""]
    if r["critical_features"]:
        out += ["| ID | Name | Binding | Issues | Your decisions |", "| --- | --- | --- | --- | --- |"]
        for c in r["critical_features"]:
            out.append(
                f"| {c['cf_id']} | {_cell(c['name'])} | {c['binding']} | {len(c['issue_ids'])} | "
                f"{', '.join(c['user_item_ids']) or '—'} |"
            )
    else:
        out.append("None declared.")
    out += ["", "## Decisions for you", ""]
    out += [
        f"- **{u['item_id']}** ({u['kind'].replace('_', ' ')}): {u['summary']}"
        + (f" {u['detail']}" if u.get("detail") and u["kind"] in ("review", "binding") else "")
        for u in decisions
    ] or ["None."]
    out += ["", "## Agent overrides", ""]
    out += [
        f"- {o['rule_id']} on {o['feature_id'] or 'part'}: {o['from']} → {o['to']}. {o['reason']}"
        for o in r["overrides"]
    ] or ["None."]
    out += ["", "## Assumption-based rules", ""]
    out += [f"- **{u['item_id']}**: {u['summary']}" for u in assumptions] or ["None triggered."]
    cov = r["coverage"]
    out += [
        "",
        "## Not checked",
        "",
        f"{cov['evaluated']} rule results were evaluated. Not evaluated (and never counted as pass):",
    ]
    reasons = {}
    for n in cov["not_evaluated"]:
        reasons.setdefault(n["reason"], []).append(n["rule_id"])
    out += [f"- {', '.join(sorted(set(ids)))}: {reason}" for reason, ids in sorted(reasons.items())] or [
        "- none"
    ]
    if cov["gaps"]:
        out.append(f"- Coverage gaps (no recognizer or measurement yet): {', '.join(cov['gaps'])}")
    if r["advisories"]:
        names = sorted({a["rule_id"] for a in r["advisories"]})
        out += ["", f"Advisories (no pass/fail; prefer larger or smaller values): {', '.join(names)}."]
    d = r["diff"]
    if d:
        out += [
            "",
            f"## Changes since iteration {d['previous_iteration']}",
            "",
            f"Resolved {len(d['resolved'])}, persisting {len(d['persisting'])}, new {len(d['new'])}."
            + (" No progress: same issues as last time." if d["no_progress"] else ""),
        ]
        out += [f"- New: {x}" for x in d["new"]]
        out += [f"- Resolved: {x}" for x in d["resolved"]]
        for g in d["critical_regressions"]:
            what = (
                "no longer binds"
                if g["kind"] == "binding_lost"
                else f"{g['parameter']} changed from {_fmt(g['previous'])} to {_fmt(g['current'])}"
            )
            out.append(f"- **Critical regression** {g['cf_id']}: {what}.")
        out += [
            f"- Unsure match for {a['previous_issue_id']}: {', '.join(a['candidates'])} ({a['reason']})"
            for a in d["ambiguities"]
        ]
    return "\n".join(out) + "\n"
