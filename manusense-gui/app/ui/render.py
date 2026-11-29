"""HTML pieces for the two role views. Pure functions: report/state in, HTML out."""
from html import escape as e

MARK = """<svg class="mark" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#18191B" stroke-width="1.2">
<circle cx="12" cy="12" r="8.5"/><path d="M12 1.5v21M1.5 12h21"/><path d="M12 3.5a8.5 8.5 0 0 1 8.5 8.5H12z" fill="#18191B"/>
<path d="M12 20.5A8.5 8.5 0 0 1 3.5 12H12z" fill="#18191B"/></svg>"""

VERDICT_LABEL = {"confirm": ("Shop confirms", "high"), "handle": ("Shop can handle it", "ok"), "discuss": ("Shop wants to discuss", "info")}


def sec(no: str, title: str, aside: str = "") -> str:
    return f'<div class="sec"><span class="no">{no}</span><span class="t">{e(title)}</span><span class="aside">{aside}</span></div>'


def brand(ctx: str = "") -> str:
    c = f'<span class="ctx">{e(ctx)}</span>' if ctx else ""
    return f'<div class="brand">{MARK}<span class="word">MANU&#8209;SENSE</span>{c}</div>'


def hero() -> str:
    return f"""<div class="hero">
<div class="kicker">{MARK}<span>Manu-Sense &nbsp;·&nbsp; CNC manufacturability &nbsp;·&nbsp; 24-679 × Autodesk</span></div>
<h1>Design intent, meet shop reality.<br><em>On the same faces.</em></h1>
<p class="lede">Manu-Sense checks a CadQuery part against one shop's real tools and limits, then keeps the designer and the machinist
talking about the exact faces that matter. Who are you today?</p></div>"""


def role_card(no: str, who: str, title: str, text: str, items: list[str]) -> str:
    li = "".join(f"<li><span>{i+1:02d}</span>{e(x)}</li>" for i, x in enumerate(items))
    return f'<div class="rc"><div class="no"><span>{no}</span><span>{e(who)}</span></div><h2>{e(title)}</h2><p>{e(text)}</p><ul>{li}</ul></div>'


def start_foot() -> str:
    return '<div class="start-foot"><span>Switch roles any time from the top bar.</span><span>Prototype · stub analyzer · 2 sample parts</span></div>'


# ------------------------------------------------------------------ shared bits
def _money(v):
    return "—" if v is None else f"${v:,.2f}"


def _impact(v):
    """A fix's change to the unit cost (cost model)."""
    if v is None:
        return ""
    if abs(v) < 0.005:
        return '<span class="save">no cost change</span>'
    return f'<span class="save">saves {_money(-v)} / unit</span>' if v < 0 else f'<span class="lock">+{_money(v)} / unit</span>'


def part_head(label: str, report: dict, role: str) -> str:
    dims = ""
    if report.get("bbox_mm"):
        x, y, z = report["bbox_mm"]
        dims = f"{x:g} × {y:g} × {z:g} mm"
    frm = "Your part" if role == "designer" else "Incoming from designer"
    return (f'<div class="part-head"><div><div class="from">{frm}</div><div class="name">{e(label)}</div></div>'
            f'<div class="dims">{dims}</div></div>')


def legend(role: str) -> str:
    ok = "Accepted by shop" if role == "designer" else "You accepted"
    return ('<div class="legend"><span><i style="background:#D9480F"></i>High</span>'
            '<span><i style="background:#E8A317"></i>Medium</span>'
            f'<span><i style="background:#2F7D57"></i>{ok}</span>'
            '<span><i style="background:#D4CEC2"></i>No issue</span>'
            '<span style="margin-left:auto;color:#8C8C88">Drag to orbit · scroll to zoom</span></div>')


def _delta(now, was, unit="", money=False, lower_is_better=True):
    if was is None or now is None or now == was:
        return '<div class="d">&nbsp;</div>'
    diff = now - was
    good = (diff < 0) == lower_is_better
    txt = (f"{'−' if diff < 0 else '+'}{_money(abs(diff))}" if money else f"{'−' if diff < 0 else '+'}{abs(diff):g}{unit}")
    return f'<div class="d {"good" if good else "bad"}">{txt}</div>'


def metrics(report: dict, base: dict | None, quantity: int, role: str) -> str:
    s = report.get("summary")
    if not s:
        return ""
    b = (base or {}).get("summary") or {}
    if role == "designer":
        cells = [
            ("Unit cost", f"{_money(s['est_cost_usd'])}", _delta(s["est_cost_usd"], b.get("est_cost_usd"), money=True)),
            ("Lead time", f"{s['est_lead_days']}<small>days</small>", _delta(s["est_lead_days"], b.get("est_lead_days"), " d")),
            ("Open issues", f"{s['issue_count']}<small>{s['high_count']} high</small>", _delta(s["issue_count"], b.get("issue_count"))),
            ("Clamps", f"{s['clamps'] if s['clamps'] is not None else '—'}", _delta(s["clamps"], b.get("clamps"))),
        ]
    else:
        cells = [
            ("Clamps", f"{s['clamps'] if s['clamps'] is not None else '—'}", '<div class="d">&nbsp;</div>'),
            ("Cycle time", f"{s['cycle_min'] if s['cycle_min'] is not None else '—'}<small>min</small>", '<div class="d">est.</div>'),
            ("Tools", f'<span style="font-size:15px;font-family:var(--mono)">{" ".join(s["tools"]) or "—"}</span>', '<div class="d">tool Ø mm</div>'),
            ("Unit cost", _money(s["est_cost_usd"]), '<div class="d">cost model</div>'),
        ]
    body = "".join(f'<div><div class="k">{k}</div><div class="v">{v}</div>{d}</div>' for k, v, d in cells)
    return f'<div class="metrics">{body}</div>'


def notice(report: dict) -> str:
    if report.get("status") == "error":
        return f'<div class="error">Could not build the part: {e(report.get("message", ""))}</div>'
    if report.get("notice"):
        return f'<div class="notice">{e(report["notice"])}</div>'
    return ""


def _thread(msgs: list[dict]) -> str:
    if not msgs:
        return ""
    out = []
    for m in msgs:
        who = "Machinist" if m["role"] == "machinist" else "Designer"
        out.append(f'<div class="msg {m["role"]}"><span class="who">{who}</span>{e(m["text"])}</div>')
    return f'<div class="thread">{"".join(out)}</div>'


def _measure(iss):
    m, lim = iss["measured"], iss["limit"]
    return f"{m['value']:g} {m['unit']}", f"{lim['value']:g} {lim['unit']}", lim.get("source", "")


# ------------------------------------------------------------------ designer cards
def designer_issues(report: dict, thread: dict, selected: str | None) -> str:
    issues = report.get("issues", [])
    if report.get("status") != "ok":
        return ""
    if not issues:
        return '<div class="empty"><b>Ready for the shop</b>No manufacturability issues against this shop profile.</div>'
    cards = []
    for iss in issues:
        verdict = iss.get("shop_verdict")
        sev = "ok" if verdict == "handle" else iss["severity"]
        chips = f'<span class="chip {iss["severity"]}">{iss["severity"]}</span>'
        if verdict:
            lab, cls = VERDICT_LABEL[verdict]
            chips += f'<span class="chip {cls}">{lab}</span>'
        meas, lim, src = _measure(iss)
        line = f'<span>Code <b>line {iss["code_line"]}</b></span>' if iss.get("code_line") else ""
        fix = ""
        fx = iss.get("suggested_fix")
        if fx:
            old, new = fx["code_diff"].split("\n")
            ov, nv = old.split("=", 1)[1].strip(), new.split("=", 1)[1].strip()
            right = (f'<span class="lock">Locked by you · ask the shop</span>' if fx.get("blocked_by_lock")
                     else _impact(fx["cost_impact_usd"]))
            fix = (f'<div class="fix"><span class="lbl">Fix</span><code>{e(fx["param"])} <span class="old">{e(ov)}</span>'
                   f'<span class="arr">→</span>{e(nv)}</code>{right}</div>')
        cards.append(
            f'<div class="iss {sev}{" sel" if iss["id"] == selected else ""}"><div class="iss-top">{chips}<span class="iss-id">{iss["id"]}</span></div>'
            f'<h3>{e(iss["title"])}</h3><p>{e(iss["explanation"])}</p>'
            f'<div class="kv"><span>Yours <b>{meas}</b></span><span>Shop limit <b>{lim}</b></span>{line}</div>'
            f'{fix}{_thread(thread.get(iss["check"], []))}</div>')
    return f'<div class="issues">{"".join(cards)}</div>'


# ------------------------------------------------------------------ machinist cards
def machinist_issues(report: dict, thread: dict, selected: str | None) -> str:
    issues = report.get("issues", [])
    if report.get("status") != "ok":
        return ""
    if not issues:
        return '<div class="empty"><b>Nothing to review</b>This part passes every check in your shop profile.</div>'
    cards = []
    for iss in issues:
        verdict = iss.get("shop_verdict")
        sev = "ok" if verdict == "handle" else iss["severity"]
        chips = f'<span class="chip {iss["severity"]}">{iss["severity"]}</span><span class="chip ghost">{e(iss["check"])}</span>'
        if verdict:
            lab, cls = VERDICT_LABEL[verdict]
            chips += f'<span class="chip {cls}">{lab.replace("Shop", "You")}</span>'
        else:
            chips += '<span class="chip ghost">awaiting you</span>'
        meas, lim, src = _measure(iss)
        faces = ", ".join(str(f) for f in iss["face_ids"]) or "—"
        fx = iss.get("suggested_fix")
        proposal = f'<span>Proposed <b>{e(fx["param"])} = {fx["new_value"]!r}</b></span>' if fx else ""
        cards.append(
            f'<div class="iss {sev}{" sel" if iss["id"] == selected else ""}"><div class="iss-top">{chips}<span class="iss-id">{iss["id"]}</span></div>'
            f'<h3>{e(iss["title"])}</h3><div class="tech">{e(iss["explanation_machinist"])}</div>'
            f'<div class="kv"><span>Measured <b>{meas}</b></span><span>Rule <b>{lim}</b> · {e(src)}</span><span>Faces <b>{faces}</b></span>{proposal}</div>'
            f'{_thread(thread.get(iss["check"], []))}</div>')
    return f'<div class="issues">{"".join(cards)}</div>'


# ------------------------------------------------------------------ before / after
def _diff(now, was):
    return 0 if now is None or was is None else now - was


def compare_table(base: dict, now: dict) -> str:
    b, n = base["summary"], now["summary"]
    rows = [
        ("Unit cost", _money(b["est_cost_usd"]), _money(n["est_cost_usd"]), _diff(n["est_cost_usd"], b["est_cost_usd"]), True),
        ("Lead time (days)", b["est_lead_days"], n["est_lead_days"], n["est_lead_days"] - b["est_lead_days"], False),
        ("Open issues", b["issue_count"], n["issue_count"], n["issue_count"] - b["issue_count"], False),
        ("Clamps", b["clamps"], n["clamps"], _diff(n["clamps"], b["clamps"]), False),
    ]
    tr = []
    for name, bv, nv, d, money in rows:
        cls = "good" if d < 0 else ("bad" if d > 0 else "")
        dt = "—" if d == 0 else (f"{'−' if d < 0 else '+'}{_money(abs(d))}" if money else f"{'−' if d < 0 else '+'}{abs(d):g}")
        tr.append(f'<tr><td>{name}</td><td class="n">{bv}</td><td class="n">{nv}</td><td class="n {cls}">{dt}</td></tr>')
    return ('<table class="cmp-table"><thead><tr><th>Metric</th><th>Rev A (as uploaded)</th><th>Current</th><th>Change</th></tr></thead>'
            f'<tbody>{"".join(tr)}</tbody></table>')


def compare_empty() -> str:
    return ('<div class="empty" style="text-align:left;padding:18px 20px">Nothing to compare yet. '
            'Apply a fix, or edit a value in the code and press <b style="display:inline;color:#18191B">Check part</b>, '
            'and rev A appears next to your current version with the change in cost and lead time.</div>')
