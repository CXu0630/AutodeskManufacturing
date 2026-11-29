"""Look and feel: warm drafting paper, ink type, one signal color per severity."""
import gradio as gr

PAPER, PANEL, INK, INK2, INK3 = "#F3F2ED", "#FBFBF8", "#18191B", "#55565A", "#8C8C88"
RULE, RULE2 = "#D9D7CF", "#E7E5DE"

SANS = [gr.themes.GoogleFont("IBM Plex Sans"), "Inter", "system-ui", "sans-serif"]
MONO = [gr.themes.GoogleFont("IBM Plex Mono"), "ui-monospace", "SFMono-Regular", "monospace"]


def build_theme():
    t = gr.themes.Base(font=SANS, font_mono=MONO, radius_size=gr.themes.sizes.radius_sm,
                       text_size=gr.themes.sizes.text_md, spacing_size=gr.themes.sizes.spacing_md)
    light = dict(
        body_background_fill=PAPER, body_text_color=INK, body_text_color_subdued=INK2,
        background_fill_primary=PANEL, background_fill_secondary=PAPER,
        block_background_fill=PANEL, block_border_color=RULE, block_border_width="1px",
        block_radius="3px", block_shadow="none", block_padding="14px",
        block_label_background_fill="transparent", block_label_border_width="0px",
        block_label_text_color=INK3, block_label_text_size="11px", block_label_text_weight="500",
        block_title_text_color=INK2, block_title_text_size="11px", block_title_text_weight="500",
        block_info_text_color=INK3,
        border_color_primary=RULE, border_color_accent=INK, color_accent=INK, color_accent_soft=RULE2,
        input_background_fill="#FFFFFF", input_border_color=RULE, input_border_color_focus=INK,
        input_radius="2px", input_shadow="none", input_shadow_focus="none",
        button_primary_background_fill=INK, button_primary_background_fill_hover="#000000",
        button_primary_text_color="#FFFFFF", button_primary_border_color=INK, button_primary_shadow="none",
        button_secondary_background_fill=PANEL, button_secondary_background_fill_hover="#FFFFFF",
        button_secondary_text_color=INK, button_secondary_border_color=RULE,
        button_secondary_border_color_hover=INK, button_secondary_shadow="none",
        button_large_radius="2px", button_medium_radius="2px", button_small_radius="2px",
        checkbox_background_color="#FFFFFF", checkbox_border_color=RULE,
        checkbox_background_color_selected=INK, checkbox_border_color_selected=INK,
        checkbox_label_background_fill=PANEL, checkbox_label_background_fill_selected="#FFFFFF",
        checkbox_label_border_color=RULE, checkbox_label_border_color_selected=INK,
        checkbox_label_text_color=INK2, checkbox_label_text_color_selected=INK, checkbox_label_shadow="none",
        panel_border_color=RULE, table_border_color=RULE2,
        table_even_background_fill="#FFFFFF", table_odd_background_fill=PANEL, table_text_color=INK,
    )
    dark = {f"{k}_dark": v for k, v in light.items() if hasattr(t, f"{k}_dark")}
    return t.set(**light, **dark)


# Always light: the palette is designed for paper.
FORCE_LIGHT_JS = """
() => {
  const u = new URL(window.location);
  if (u.searchParams.get('__theme') !== 'light') { u.searchParams.set('__theme', 'light'); window.location.replace(u); }
}
"""

CSS = """
:root{
  --paper:#F3F2ED; --panel:#FBFBF8; --ink:#18191B; --ink2:#55565A; --ink3:#8C8C88;
  --rule:#D9D7CF; --rule2:#E7E5DE;
  --high:#C2410C; --high-face:#D9480F; --high-bg:#FBEEE7;
  --med:#9A6A06; --med-face:#E8A317; --med-bg:#FAF2DE;
  --ok:#2F7D57; --ok-bg:#E5F1EA; --info:#2F5D9E; --info-bg:#E8EEF7;
  --mono:'IBM Plex Mono', ui-monospace, SFMono-Regular, monospace;
}
.gradio-container{max-width:1480px !important; margin:0 auto !important; padding:0 28px 40px !important;}
footer{display:none !important;}
.gradio-container .prose, .gradio-container p{color:var(--ink);}
.html-container{padding:0 !important;}

/* ---------- labels: drawing title-block style ---------- */
.gradio-container span[data-testid="block-info"], .gradio-container label[data-testid="block-label"]:not(.sr-only){font-family:var(--mono) !important; text-transform:uppercase; letter-spacing:.08em; font-size:10.5px !important; color:var(--ink3) !important; font-weight:400 !important;}
.gradio-container button.secondary{border:1px solid var(--rule) !important;}
.gradio-container button.secondary:hover{border-color:var(--ink) !important;}
.issue-pick label span, .gradio-container fieldset label span{font-size:13px;}
.sec{display:flex; align-items:baseline; gap:10px; margin:2px 0 10px; padding-bottom:8px; border-bottom:1px solid var(--ink);}
.sec .no{font-family:var(--mono); font-size:11px; color:var(--ink3);}
.sec .t{font-family:var(--mono); font-size:11px; letter-spacing:.12em; text-transform:uppercase; color:var(--ink); font-weight:500;}
.sec .aside{margin-left:auto; font-size:12px; color:var(--ink2);}

/* ---------- top bar ---------- */
#topbar{align-items:center; border-bottom:1px solid var(--rule); padding:14px 0 12px; margin-bottom:18px; gap:16px; background:transparent;}
.brand{display:flex; align-items:center; gap:12px;}
.brand .mark{width:22px; height:22px;}
.brand .word{font-family:var(--mono); font-weight:500; letter-spacing:.18em; font-size:13px; color:var(--ink);}
.brand .ctx{font-size:12px; color:var(--ink3); border-left:1px solid var(--rule); padding-left:12px;}
#role-toggle{max-width:300px; margin-left:auto; background:transparent !important; border:0 !important; padding:0 !important;}
#role-toggle .wrap{display:flex !important; gap:0 !important; border:1px solid var(--ink); border-radius:2px; overflow:hidden; width:fit-content; margin-left:auto;}
#role-toggle label{margin:0 !important; border:0 !important; border-radius:0 !important; padding:7px 18px !important; background:transparent !important; box-shadow:none !important; cursor:pointer;}
#role-toggle label + label{border-left:1px solid var(--ink) !important;}
#role-toggle label span{font-family:var(--mono) !important; font-size:11px !important; letter-spacing:.1em; text-transform:uppercase; color:var(--ink) !important;}
#role-toggle label.selected{background:var(--ink) !important;}
#role-toggle label.selected span{color:#fff !important;}
#role-toggle input{display:none !important;}

/* ---------- start screen ---------- */
#start{min-height:88vh; justify-content:center; max-width:980px; margin:0 auto; padding-top:24px;}
.hero .kicker{font-family:var(--mono); font-size:11px; letter-spacing:.14em; text-transform:uppercase; color:var(--ink3); margin-bottom:28px; display:flex; align-items:center; gap:12px;}
.hero h1{font-size:46px; line-height:1.08; font-weight:400; letter-spacing:-.022em; margin:0 0 18px; color:var(--ink); max-width:760px;}
.hero h1 em{font-style:normal; color:var(--ink3);}
.hero p.lede{font-size:16px; line-height:1.55; color:var(--ink2); max-width:620px; margin:0 0 40px;}
#role-cards{gap:20px;}
.role-card{border:1px solid var(--ink) !important; background:var(--panel) !important; border-radius:2px !important; padding:24px 24px 20px !important; gap:18px !important; transition:background .15s;}
.role-card:hover{background:#fff !important;}
.rc .no{font-family:var(--mono); font-size:11px; letter-spacing:.12em; color:var(--ink3); display:flex; justify-content:space-between;}
.rc h2{font-size:24px; font-weight:500; letter-spacing:-.01em; margin:22px 0 8px; color:var(--ink);}
.rc p{font-size:14px; line-height:1.55; color:var(--ink2); margin:0 0 14px;}
.rc ul{list-style:none; padding:0; margin:0; border-top:1px solid var(--rule2);}
.rc li{font-size:13px; color:var(--ink2); padding:8px 0; border-bottom:1px solid var(--rule2); display:flex; gap:10px;}
.rc li span{font-family:var(--mono); font-size:11px; color:var(--ink3); width:22px;}
.role-card button{justify-content:space-between !important; font-family:var(--mono) !important; letter-spacing:.08em; text-transform:uppercase; font-size:12px !important; padding:12px 16px !important;}
.start-foot{font-size:12px; color:var(--ink3); margin-top:22px; display:flex; justify-content:space-between; font-family:var(--mono); letter-spacing:.04em;}

/* ---------- panels ---------- */
.panel{background:var(--panel) !important; border:1px solid var(--rule) !important; border-radius:3px !important; padding:16px !important; gap:12px !important;}
.panel > .block, .panel .form{border:0 !important; background:transparent !important; box-shadow:none !important;}
.panel .block{padding-left:0 !important; padding-right:0 !important;}
.flat{border:0 !important; background:transparent !important; padding:0 !important;}
.viewer{border:1px solid var(--rule2) !important; border-radius:2px !important; background:#ECEBE5 !important; padding:0 !important; overflow:hidden;}
.viewer canvas{background:#ECEBE5 !important;}
.cm-editor, .cm-gutters{font-family:var(--mono) !important; font-size:12.5px !important;}
.cm-gutters{background:var(--panel) !important; border-right:1px solid var(--rule2) !important; color:var(--ink3) !important;}
.btn-row{gap:8px !important;}
button.primary, button.secondary{font-weight:500 !important; letter-spacing:.01em;}

/* ---------- part header + summary ---------- */
.part-head{display:flex; justify-content:space-between; align-items:flex-end; margin-bottom:10px;}
.part-head .name{font-size:18px; font-weight:500; letter-spacing:-.01em;}
.part-head .from{font-size:12px; color:var(--ink3); margin-bottom:3px;}
.part-head .dims{font-family:var(--mono); font-size:11.5px; color:var(--ink2);}
.legend{display:flex; gap:16px; font-size:12px; color:var(--ink2); margin-top:10px; flex-wrap:wrap;}
.legend i{display:inline-block; width:10px; height:10px; margin-right:6px; vertical-align:-1px; border-radius:1px;}
.metrics{display:grid; grid-template-columns:repeat(4,1fr); border:1px solid var(--rule); border-radius:2px; margin-top:14px; background:#fff;}
.metrics > div{padding:12px 14px; border-left:1px solid var(--rule2);}
.metrics > div:first-child{border-left:0;}
.metrics .k{font-family:var(--mono); font-size:10px; letter-spacing:.1em; text-transform:uppercase; color:var(--ink3);}
.metrics .v{font-size:22px; font-weight:400; letter-spacing:-.01em; margin-top:4px; font-variant-numeric:tabular-nums;}
.metrics .v small{font-size:12px; color:var(--ink3); margin-left:3px;}
.metrics .d{font-family:var(--mono); font-size:11px; margin-top:2px; color:var(--ink3);}
.metrics .d.good{color:var(--ok);} .metrics .d.bad{color:var(--high);}
.notice{font-size:12.5px; color:var(--ink2); background:var(--info-bg); border-left:2px solid var(--info); padding:8px 12px; margin-top:10px;}
.error{font-size:12.5px; color:var(--high); background:var(--high-bg); border-left:2px solid var(--high); padding:8px 12px; font-family:var(--mono);}

/* ---------- issue cards ---------- */
.issues{display:flex; flex-direction:column; gap:10px;}
.iss{border:1px solid var(--rule); border-left:3px solid var(--rule); background:#fff; padding:14px 16px; border-radius:2px;}
.iss.high{border-left-color:var(--high-face);} .iss.medium{border-left-color:var(--med-face);} .iss.ok{border-left-color:var(--ok);}
.iss.sel{outline:1px solid var(--ink); outline-offset:-1px;}
.iss-top{display:flex; align-items:center; gap:8px; margin-bottom:6px;}
.chip{font-family:var(--mono); font-size:10px; letter-spacing:.1em; text-transform:uppercase; padding:2px 7px; border-radius:2px; font-weight:500;}
.chip.high{background:var(--high-bg); color:var(--high);} .chip.medium{background:var(--med-bg); color:var(--med);}
.chip.ok{background:var(--ok-bg); color:var(--ok);} .chip.info{background:var(--info-bg); color:var(--info);}
.chip.ghost{background:transparent; color:var(--ink3); border:1px solid var(--rule);}
.iss-id{font-family:var(--mono); font-size:11px; color:var(--ink3); margin-left:auto;}
.iss h3{font-size:15px; font-weight:500; margin:2px 0 6px; color:var(--ink); letter-spacing:-.005em;}
.iss p{font-size:13px; line-height:1.55; color:var(--ink2); margin:0 0 10px;}
.iss .tech{font-family:var(--mono); font-size:11.5px; line-height:1.6; color:var(--ink); background:var(--panel); border:1px solid var(--rule2); padding:8px 10px; margin:0 0 10px;}
.kv{display:flex; flex-wrap:wrap; gap:4px 18px; font-size:12px; color:var(--ink3); margin-bottom:10px;}
.kv b{color:var(--ink); font-weight:500; font-family:var(--mono); font-size:11.5px;}
.fix{display:flex; align-items:center; gap:12px; border-top:1px dashed var(--rule); padding-top:10px; font-size:12.5px;}
.fix .lbl{font-family:var(--mono); font-size:10px; letter-spacing:.1em; text-transform:uppercase; color:var(--ink3);}
.fix code{font-family:var(--mono); font-size:12px; background:var(--panel); border:1px solid var(--rule2); padding:2px 7px; color:var(--ink);}
.fix code .old{color:var(--ink3); text-decoration:line-through;} .fix code .arr{color:var(--ink3); margin:0 5px;}
.fix .save{margin-left:auto; font-family:var(--mono); font-size:12px; color:var(--ok);}
.fix .lock{margin-left:auto; font-family:var(--mono); font-size:11px; color:var(--med);}
.thread{margin-top:10px; display:flex; flex-direction:column; gap:6px;}
.msg{font-size:12.5px; line-height:1.5; padding:8px 10px; border-radius:2px; color:var(--ink);}
.msg .who{font-family:var(--mono); font-size:10px; letter-spacing:.1em; text-transform:uppercase; display:block; margin-bottom:2px;}
.msg.machinist{background:var(--info-bg);} .msg.machinist .who{color:var(--info);}
.msg.designer{background:var(--panel); border:1px solid var(--rule2);} .msg.designer .who{color:var(--ink2);}
.empty{border:1px dashed var(--rule); padding:28px; text-align:center; color:var(--ink3); font-size:13px;}
.empty b{display:block; color:var(--ok); font-weight:500; font-size:15px; margin-bottom:4px;}

/* ---------- compare ---------- */
.cmp-table{width:100%; border-collapse:collapse; font-size:13px; background:#fff; border:1px solid var(--rule);}
.cmp-table th{font-family:var(--mono); font-size:10px; letter-spacing:.1em; text-transform:uppercase; color:var(--ink3); text-align:left; font-weight:500; padding:9px 12px; border-bottom:1px solid var(--ink);}
.cmp-table td{padding:9px 12px; border-bottom:1px solid var(--rule2); font-variant-numeric:tabular-nums;}
.cmp-table td.n{font-family:var(--mono); font-size:12.5px;} .cmp-table td.good{color:var(--ok);} .cmp-table td.bad{color:var(--high);}
.cap{font-family:var(--mono); font-size:10.5px; letter-spacing:.1em; text-transform:uppercase; color:var(--ink3); margin:0 0 6px;}

/* ---------- controls inside panels ---------- */
.ctl-label{font-family:var(--mono); font-size:10.5px; letter-spacing:.1em; text-transform:uppercase; color:var(--ink3); margin:6px 0 -4px;}
.issue-pick .wrap{flex-direction:column !important; gap:4px !important;}
.issue-pick label{width:100%; justify-content:flex-start;}
.status-line{font-size:12.5px; color:var(--ok); font-family:var(--mono);}
.hint{font-size:12px; color:var(--ink3); line-height:1.5;}
"""
CSS += """
.hero .kicker .mark{width:16px; height:16px;}
.role-card button.secondary{border:1px solid var(--ink) !important;}
"""
CSS += """
.gradio-container table{font-size:12.5px !important;}
.gradio-container table td, .gradio-container table th{font-size:12.5px !important; padding:6px 8px !important;}
.gradio-container table th{font-family:var(--mono) !important; font-weight:500 !important; font-size:10.5px !important; text-transform:uppercase; letter-spacing:.06em; color:var(--ink2) !important;}
.metrics .k{white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
"""
CSS += """
.gradio-container table td *, .gradio-container table td{font-size:12.5px !important; font-family:var(--mono) !important;}
.gradio-container table th *{font-size:10.5px !important;}
"""
CSS += """
[data-testid="dataframe"] td, [data-testid="dataframe"] td *, .table-wrap td, .table-wrap td *{font-size:12.5px !important; line-height:1.3 !important;}
[data-testid="dataframe"] th, [data-testid="dataframe"] th *, .table-wrap th, .table-wrap th *{font-size:10.5px !important; overflow:visible !important; text-overflow:clip !important;}
"""
