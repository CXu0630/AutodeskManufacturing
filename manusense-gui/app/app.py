"""Manu-Sense GUI: one app, two roles (designer and machinist) sharing one part.

Run:  python app.py   then open http://localhost:7860
"""
from __future__ import annotations

import copy

import gradio as gr

from backend import geometry as geo
from backend import stub
from backend.samples import SAMPLES
from backend.shop import TOOL_COLUMNS, new_shop
from ui import render as R
from ui.theme import CSS, FORCE_LIGHT_JS, build_theme

VIEW_BG = (0.925, 0.922, 0.898, 1.0)
CAMERA = (35, 62, None)
DEFAULT_SAMPLE = "sensor_bracket"
DEFAULT_QTY = 10


# ------------------------------------------------------------------ state
def new_state(sample: str = DEFAULT_SAMPLE) -> dict:
    code = SAMPLES[sample]["code"]
    return {
        "sample": sample, "code": code, "original_code": code, "quantity": DEFAULT_QTY,
        "locked": [], "shop": new_shop(), "shop_updated": False,
        "verdicts": {}, "thread": {}, "d_sel": None, "m_sel": None,
    }


def _run(code: str, S: dict):
    part = stub.load_part(code)
    rep = stub.analyze(code, part, S["shop"], S["locked"], S["verdicts"])
    for iid, v in stub.fix_costs(code, rep, S["shop"]["material"]).items():
        next(i for i in rep["issues"] if i["id"] == iid)["suggested_fix"]["cost_impact_usd"] = v
    return part, rep


def _glb(part, rep, selected=None, tag=""):
    """Model3D update with the colored GLB and a camera fitted to the part size."""
    if part.status != "ok":
        return gr.update(value=None)
    return gr.update(value=geo.export_glb(part, stub.face_colors(rep, selected), tag), camera_position=geo.camera_for(part))


def _choices(rep):
    return [("All issues", "")] + [(f'{i["id"]}  ·  {i["title"]}', i["id"]) for i in rep.get("issues", [])]


def _find(rep, iid):
    for i in rep.get("issues", []):
        if i["id"] == iid:
            return i
    return None


# ------------------------------------------------------------------ one render for everything
def render_all(S: dict):
    part, rep = _run(S["code"], S)
    base_part, base = _run(S["original_code"], S)
    ids = {i["id"] for i in rep.get("issues", [])}
    if S["d_sel"] not in ids:
        S["d_sel"] = None
    if S["m_sel"] not in ids:
        S["m_sel"] = None
    label = SAMPLES.get(S["sample"], {}).get("label", "Custom part")
    changed = S["code"] != S["original_code"] and part.status == "ok" and base_part.status == "ok"
    shop = S["shop"]
    shop_line = (f'<div class="hint">Checked against <b>{shop["name"]} · {shop["machine"]}</b>, {shop["material"]}'
                 f'{" · profile updated by the machinist" if S["shop_updated"] else ""}.</div>')
    d_issue_aside = f'{rep["summary"]["issue_count"]} open' if rep.get("summary") else ""
    m_open = sum(1 for i in rep.get("issues", []) if not i.get("shop_verdict"))

    return (
        S,
        # designer
        gr.update(value=S["code"]),
        R.part_head(label, rep, "designer") ,
        gr.update(),
        R.legend("designer") + R.metrics(rep, base if changed else None, S["quantity"], "designer") + R.notice(rep) ,
        R.sec("03", "What the shop will flag", d_issue_aside) + R.designer_issues(rep, S["thread"], S["d_sel"]),
        gr.update(choices=_choices(rep), value=S["d_sel"] or ""),
        shop_line,
        gr.update(visible=changed),
        gr.update(),
        gr.update(),
        R.compare_table(base, rep) if changed and base.get("summary") else R.compare_empty(),
        # machinist
        R.part_head(label, rep, "machinist"),
        gr.update(),
        R.legend("machinist") + R.metrics(rep, None, S["quantity"], "machinist") + R.notice(rep),
        R.sec("03", "Flags to review", f"{m_open} awaiting you") + R.machinist_issues(rep, S["thread"], S["m_sel"]),
        gr.update(choices=_choices(rep)[1:], value=S["m_sel"]),
    )


# ------------------------------------------------------------------ handlers
def models_refresh(S):
    """Second pass that sends the 3D models, after any view change has made them visible.

    Gradio's Model3D only builds its canvas when it receives a value while visible,
    and it skips a value it already has, so each pass alternates the file tag.
    """
    S["nonce"] = S.get("nonce", 0) + 1
    n = S["nonce"] % 2
    part, rep = _run(S["code"], S)
    d = _glb(part, rep, S["d_sel"], f"d{n}")
    m = _glb(part, rep, S["m_sel"], f"m{n}")
    a = b = gr.update(value=None)
    if S["code"] != S["original_code"]:
        base_part, base = _run(S["original_code"], S)
        if part.status == "ok" and base_part.status == "ok":
            a, b = _glb(base_part, base, None, f"a{n}"), _glb(part, rep, None, f"b{n}")
    return S, d, m, a, b


# Model3D only builds its 3D canvas when it receives a value while visible,
# so every view change re-sends the full render.
def choose_role(role, S):
    return (gr.update(visible=False), gr.update(visible=True), gr.update(value=role),
            gr.update(visible=role == "Designer"), gr.update(visible=role == "Designer"),
            gr.update(visible=role == "Machinist"), *render_all(S))


def switch_role(role, S):
    return (gr.update(visible=role == "Designer"), gr.update(visible=role == "Designer"),
            gr.update(visible=role == "Machinist"), *render_all(S))


def pick_sample(sample, S):
    keep = {k: S[k] for k in ("shop", "shop_updated", "locked", "quantity")}
    S = new_state(sample)
    S.update(keep)
    return render_all(S)


def analyze_code(code, qty, locked, S):
    S["code"], S["quantity"], S["locked"] = code, int(qty or 1), locked or []
    return render_all(S)


def select_d(iid, S):
    S["d_sel"] = iid or None
    return render_all(S)


def select_m(iid, S):
    S["m_sel"] = iid or None
    return render_all(S)


def apply_selected(S):
    part, rep = _run(S["code"], S)
    targets = [_find(rep, S["d_sel"])] if S["d_sel"] else rep.get("issues", [])[:1]
    for iss in targets:
        if iss and iss.get("suggested_fix") and not iss["suggested_fix"].get("blocked_by_lock"):
            S["code"] = stub.apply_fix(S["code"], iss)
    S["d_sel"] = None
    return render_all(S)


def apply_all(S):
    for _ in range(6):   # fixes interact, so re-check after each one
        part, rep = _run(S["code"], S)
        todo = [i for i in rep.get("issues", []) if i.get("suggested_fix") and not i["suggested_fix"].get("blocked_by_lock")
                and i.get("shop_verdict") != "handle"]
        if not todo:
            break
        S["code"] = stub.apply_fix(S["code"], todo[0])
    S["d_sel"] = None
    return render_all(S)


def reset_part(S):
    S["code"], S["d_sel"], S["m_sel"] = S["original_code"], None, None
    return render_all(S)


def _post(S, iid, role, text, verdict=None):
    part, rep = _run(S["code"], S)
    iss = _find(rep, iid) or (rep.get("issues") or [None])[0]
    if not iss:
        return S
    if verdict:
        S["verdicts"][iss["check"]] = verdict
    if text and text.strip():
        S["thread"].setdefault(iss["check"], []).append({"role": role, "text": text.strip()})
    return S


def designer_message(text, S):
    S = _post(S, S["d_sel"], "designer", text)
    return (*render_all(S), "")


VERDICTS = {"Confirm the flag": "confirm", "We can handle it": "handle", "Needs discussion": "discuss"}


def machinist_reply(iid, verdict, text, S):
    S["m_sel"] = iid
    S = _post(S, iid, "machinist", text, VERDICTS.get(verdict))
    return (*render_all(S), "")


def save_shop(name, machine, axes, material, min_wall, min_drill, ratio, rate, tools, S):
    shop = S["shop"]
    rows = tools.values.tolist() if hasattr(tools, "values") else tools
    shop.update({
        "name": name or shop["name"], "machine": machine or shop["machine"],
        "axes": 5 if str(axes).startswith("5") else 3, "material": material,
        "min_wall_mm": float(min_wall), "min_drill_mm": float(min_drill),
        "max_drill_depth_ratio": float(ratio), "rate_usd_hr": float(rate),
        "tools": [r for r in rows if r and str(r[0]).strip()],
    })
    S["shop_updated"] = True
    return (*render_all(S), '<div class="status-line">Saved. Designers are now checked against these limits.</div>')


# ------------------------------------------------------------------ layout
def build():
    shop0 = new_shop()
    with gr.Blocks(title="Manu-Sense") as demo:
        S = gr.State(new_state())

        # ---------------- start screen
        with gr.Column(elem_id="start") as start:
            gr.HTML(R.hero())
            with gr.Row(elem_id="role-cards", equal_height=True):
                with gr.Column(elem_classes="role-card"):
                    gr.HTML(R.role_card("01", "Designer", "I design the part",
                                        "Bring a CadQuery model. See what this shop can't cut, why, and the smallest change that fixes it.",
                                        ["See problem faces on the model", "Read each flag in plain language",
                                         "Apply a fix and compare cost"]))
                    go_d = gr.Button("Enter as designer   →", variant="primary")
                with gr.Column(elem_classes="role-card"):
                    gr.HTML(R.role_card("02", "Machinist", "I make the part",
                                        "Teach the tool your machines and cutters once. Review flagged parts and tell designers what you can really do.",
                                        ["Set tools, reach and minimum walls", "Confirm or override each flag",
                                         "Reply on the exact faces"]))
                    go_m = gr.Button("Enter as machinist   →", variant="secondary")
            gr.HTML(R.start_foot())

        # ---------------- app
        with gr.Column(visible=False) as app:
            with gr.Row(elem_id="topbar"):
                gr.HTML(R.brand("CNC manufacturability check"))
                role = gr.Radio(["Designer", "Machinist"], value="Designer", show_label=False,
                                container=False, elem_id="role-toggle")

            # ===== DESIGNER =====
            with gr.Row(equal_height=False) as dview:
                with gr.Column(scale=4, elem_classes="panel"):
                    gr.HTML(R.sec("01", "Part"))
                    d_sample = gr.Dropdown([(v["label"], k) for k, v in SAMPLES.items()], value=DEFAULT_SAMPLE,
                                           label="Sample part")
                    d_code = gr.Code(SAMPLES[DEFAULT_SAMPLE]["code"], language="python", label="CadQuery code",
                                     lines=22, max_lines=22, interactive=True)
                    with gr.Row():
                        d_qty = gr.Number(DEFAULT_QTY, label="Quantity", precision=0, minimum=1, scale=1)
                        d_lock = gr.CheckboxGroup(stub.LOCK_OPTIONS, label="Keep fixed (design intent)", scale=3)
                    d_shop = gr.HTML()
                    with gr.Row(elem_classes="btn-row"):
                        d_run = gr.Button("Check part", variant="primary", scale=3)
                        d_reset = gr.Button("Reset to rev A", variant="secondary", scale=2)

                with gr.Column(scale=5, elem_classes="panel"):
                    gr.HTML(R.sec("02", "Model"))
                    d_head = gr.HTML()
                    d_model = gr.Model3D(height=430, show_label=False, clear_color=VIEW_BG, camera_position=CAMERA,
                                         elem_classes="viewer", interactive=False)
                    d_metrics = gr.HTML()

                with gr.Column(scale=5, elem_classes="panel"):
                    d_issues = gr.HTML()
                    gr.HTML('<div class="ctl-label">Focus on</div>')
                    d_pick = gr.Radio([], show_label=False, container=False, elem_classes="issue-pick")
                    with gr.Row(elem_classes="btn-row"):
                        d_fix = gr.Button("Apply fix", variant="primary")
                        d_fix_all = gr.Button("Apply all fixes", variant="secondary")
                    d_msg = gr.Textbox(label="Note to the machinist on the focused issue",
                                       placeholder="e.g. This wall is thin on purpose, it's a flexure.", lines=2)
                    d_send = gr.Button("Send note", variant="secondary", size="sm")

            with gr.Column(elem_classes="panel cmp-wrap") as d_cmp_wrap:
              with gr.Column(elem_classes="flat") as d_cmp:
                gr.HTML(R.sec("04", "Before / after", "Rev A as uploaded vs. your current code"))
                with gr.Row():
                    with gr.Column(scale=6, visible=False) as cmp_models:
                        with gr.Row():
                            with gr.Column():
                                gr.HTML('<div class="cap">Rev A</div>')
                                cmp_a = gr.Model3D(height=300, show_label=False, clear_color=VIEW_BG, camera_position=CAMERA,
                                                   elem_classes="viewer", interactive=False)
                            with gr.Column():
                                gr.HTML('<div class="cap">Current</div>')
                                cmp_b = gr.Model3D(height=300, show_label=False, clear_color=VIEW_BG, camera_position=CAMERA,
                                                   elem_classes="viewer", interactive=False)
                    with gr.Column(scale=4):
                        gr.HTML('<div class="cap">Shop estimate</div>')
                        cmp_t = gr.HTML()

            # ===== MACHINIST =====
            with gr.Row(equal_height=False, visible=False) as mview:
                with gr.Column(scale=4, elem_classes="panel"):
                    gr.HTML(R.sec("01", "Your shop", "Designers are checked against this"))
                    with gr.Row():
                        m_name = gr.Textbox(shop0["name"], label="Shop")
                        m_machine = gr.Textbox(shop0["machine"], label="Machine")
                    with gr.Row():
                        m_axes = gr.Radio(["3-axis", "5-axis"], value="3-axis", label="Axes")
                        m_mat = gr.Dropdown(["Aluminum 6061", "Aluminum 7075", "Steel 1018", "Delrin (POM)"],
                                            value=shop0["material"], label="Material")
                    with gr.Row():
                        m_wall = gr.Number(shop0["min_wall_mm"], label="Min wall (mm)")
                        m_drill = gr.Number(shop0["min_drill_mm"], label="Min drill (mm)")
                        m_ratio = gr.Number(shop0["max_drill_depth_ratio"], label="Max drill depth (× Ø)")
                        m_rate = gr.Number(shop0["rate_usd_hr"], label="Rate ($/h)")
                    m_tools = gr.Dataframe(value=shop0["tools"], headers=TOOL_COLUMNS, label="Tool library",
                                           datatype=["str", "str", "number", "number"], interactive=True,
                                           row_count=(3, "dynamic"), column_count=(4, "fixed"),
                                           column_widths=["18%", "42%", "18%", "22%"])
                    m_save = gr.Button("Save shop profile", variant="primary")
                    m_status = gr.HTML()

                with gr.Column(scale=5, elem_classes="panel"):
                    gr.HTML(R.sec("02", "Incoming part"))
                    m_head = gr.HTML()
                    m_model = gr.Model3D(height=430, show_label=False, clear_color=VIEW_BG, camera_position=CAMERA,
                                         elem_classes="viewer", interactive=False)
                    m_metrics = gr.HTML()

                with gr.Column(scale=5, elem_classes="panel"):
                    m_issues = gr.HTML()
                    gr.HTML('<div class="ctl-label">Reply on</div>')
                    m_pick = gr.Radio([], show_label=False, container=False, elem_classes="issue-pick")
                    m_verdict = gr.Radio(list(VERDICTS), value="Confirm the flag", label="Your call")
                    m_msg = gr.Textbox(label="Note to the designer", lines=2,
                                       placeholder="e.g. R3 lets us use the 6 mm cutter, half the cycle time.")
                    m_send = gr.Button("Send to designer", variant="primary")

        # ---------------- wiring
        OUT = [S, d_code, d_head, d_model, d_metrics, d_issues, d_pick, d_shop, cmp_models, cmp_a, cmp_b, cmp_t,
               m_head, m_model, m_metrics, m_issues, m_pick]

        VIEWS = [dview, d_cmp_wrap, mview]
        MODELS = [S, d_model, m_model, cmp_a, cmp_b]
        go_d.click(lambda s: choose_role("Designer", s), S, [start, app, role, *VIEWS] + OUT).then(models_refresh, S, MODELS)
        go_m.click(lambda s: choose_role("Machinist", s), S, [start, app, role, *VIEWS] + OUT).then(models_refresh, S, MODELS)
        role.input(switch_role, [role, S], VIEWS + OUT).then(models_refresh, S, MODELS)

        d_sample.change(pick_sample, [d_sample, S], OUT).then(models_refresh, S, MODELS)
        d_run.click(analyze_code, [d_code, d_qty, d_lock, S], OUT).then(models_refresh, S, MODELS)
        d_lock.change(analyze_code, [d_code, d_qty, d_lock, S], OUT).then(models_refresh, S, MODELS)
        d_reset.click(reset_part, S, OUT).then(models_refresh, S, MODELS)
        d_pick.input(select_d, [d_pick, S], OUT).then(models_refresh, S, MODELS)
        d_fix.click(apply_selected, S, OUT).then(models_refresh, S, MODELS)
        d_fix_all.click(apply_all, S, OUT).then(models_refresh, S, MODELS)
        d_send.click(designer_message, [d_msg, S], OUT + [d_msg]).then(models_refresh, S, MODELS)

        m_pick.input(select_m, [m_pick, S], OUT).then(models_refresh, S, MODELS)
        m_send.click(machinist_reply, [m_pick, m_verdict, m_msg, S], OUT + [m_msg]).then(models_refresh, S, MODELS)
        m_save.click(save_shop, [m_name, m_machine, m_axes, m_mat, m_wall, m_drill, m_ratio, m_rate, m_tools, S],
                     OUT + [m_status]).then(models_refresh, S, MODELS)

        demo.load(render_all, S, OUT)
    return demo


if __name__ == "__main__":
    build().launch(theme=build_theme(), css=CSS, js=FORCE_LIGHT_JS, server_name="0.0.0.0",
                   allowed_paths=[geo.CACHE_DIR])
