"""Click through the designer flow in headless Chrome: the usability regressions on stale results and pasted parts
(usability/round1/README.md #1, #4, #7), then file upload, the shop quote, whole-part checks, machinist limits and
verdicts, AI buttons without a key, export, reload, API keys typed into the UI, the verdict and grouped cards, removed features, the glossary,
the check-file hand-off, multi-face labels, importing settings onto a revision, the demo's settings files, dropping a settings file, the ghosted view, steady tabs, the cards' source line, the round 3 fixes and restored agent changes (sections 8-28). Not a pytest test: it needs a built web/dist, Google Chrome and Playwright.

    pip install playwright                       # uses the installed Google Chrome, no browser download
    cd web && npm run build && cd ..
    python click_through.py                      # starts the API on a free port, prints PASS/FAIL, exits 1 on a FAIL
    python click_through.py --url http://127.0.0.1:8000 --shots /tmp/shots   # against a running API; save screenshots

Test parts: ../usability/test-parts (00_clean_plate, 01_sharp_corners, 02_thin_wall, 04_small_deep_hole), or --parts <dir>.
"""
from __future__ import annotations

import argparse
import json
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--url", help="a running API (default: start one)")
ap.add_argument("--parts", type=Path, default=HERE.parent / "usability" / "test-parts")
ap.add_argument("--shots", type=Path, help="save a screenshot per step here")
args = ap.parse_args()

clean, corners, thin = ((args.parts / f"{n}.py").read_text() for n in ("00_clean_plate", "01_sharp_corners", "02_thin_wall"))
SYNTAX_ERR = clean.replace("box(80, 60, 15)", "box(80, 60, 15")              # unbalanced paren
RUNTIME_ERR = clean.replace(".fillet(4)", ".fillet(40)")                     # BRep_API: command not done
CORNERS_EDIT = corners.replace("import cadquery as cq", "import cadquery as cq\n# edited")
assert SYNTAX_ERR != clean and RUNTIME_ERR != clean and CORNERS_EDIT != corners, "test parts changed: update the edits"
results: list[bool] = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def start_api() -> tuple[str, subprocess.Popen]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "api:app", "--port", str(port)], cwd=HERE / "app",
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(url + "/api/shop/default", timeout=1); return url, proc
        except OSError:
            time.sleep(0.5)
    proc.kill(); sys.exit("API did not start")


# ---------------------------------------------------------------- page helpers
def shot(page, name):
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True); page.screenshot(path=args.shots / f"{name}.png")


def editor(page):                    # step 1's editable CadQuery textarea
    return page.locator(".code:not(.readonly) textarea")


def paste(page, code):               # a real paste over the whole text: what marks a new part
    page.evaluate("t => navigator.clipboard.writeText(t)", code)
    editor(page).click(); page.keyboard.press("ControlOrMeta+A"); page.keyboard.press("ControlOrMeta+V")
    page.wait_for_function("t => document.querySelector('.code:not(.readonly) textarea').value === t", arg=code)


def edit(page, code):                # typing changes: an edit of the same part
    editor(page).fill(code)


def on_check_screen(page):
    return page.locator("text=What the shop will flag").count() > 0


def checked_code(page):              # step 2's read-only "Current code": the code the results belong to
    return page.locator(".code.readonly textarea").input_value()


def panel(page, title):
    return page.locator(".panel", has_text=title).first.inner_text()


def wait_results(page, timeout=120):
    """Until panel 03 shows a final state (cards, Ready, Not checked or Check failed)."""
    end = time.time() + timeout
    while time.time() < end:
        t = panel(page, "What the shop will flag")
        if "Checking this model" not in t and any(k in t for k in (" open", "Ready for the shop", "Not checked", "Check failed")):
            return t
        time.sleep(0.3)
    return panel(page, "What the shop will flag")


def wait_idle(page, timeout=120):    # no build running
    page.wait_for_function("() => ![...document.querySelectorAll('button')].some(b => b.textContent.includes('Building'))",
                           timeout=timeout * 1000)


def click_check(page):
    page.get_by_role("button", name="Check part →").click()


def to_check(page):                  # after a Check that should succeed
    page.locator("text=What the shop will flag").wait_for(timeout=120_000)
    return wait_results(page)


def go_step1(page):
    page.locator(".stepper button", has_text="Part & intent").click(); editor(page).wait_for()


def badge(page):                     # step 2's issue-count chip in the top bar
    chip = page.locator(".stepper button", has_text="Check & fix").locator(".chip")
    return chip.get_attribute("class") if chip.count() else ""


def flat(t, n=140):
    return t[:n].replace("\n", " | ")


# ---------------------------------------------------------------- run
url, proc = (args.url, None) if args.url else start_api()
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000}, permissions=["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        page.goto(url)
        page.get_by_text("Enter as designer").first.click()
        editor(page).wait_for()
        page.wait_for_function("() => document.querySelector('.code textarea')?.value.length > 0")   # sample loaded
        wait_idle(page)
        sample_title = page.locator(".part-head .name").inner_text()

        # 1. Paste a new part, no Build, Check part: checks the pasted part, not the sample (#1).
        paste(page, corners); click_check(page); t = to_check(page); shot(page, "1_pasted_unbuilt")
        check("unbuilt paste: Check builds it and checks the pasted code", checked_code(page) == corners)
        check("unbuilt paste: results are 01_sharp_corners'", "corner" in t.lower() and "3 open" in t, flat(t))   # 7 findings + tooling, 3 cards

        # 2. The pasted part is its own rev A (#4): title, max size, baseline.
        title = page.locator(".part-head .name").first.inner_text()
        dims = page.locator(".part-head .dims").first.inner_text().replace(" mm", "")
        intent = panel(page, "Your intent")
        maxsize = intent.split("Max size:")[1].split("mm")[0].strip() if "Max size:" in intent else ""
        num = lambda s: [round(float(x), 1) for x in s.replace("×", " ").split()]
        check("pasted part: title is not the sample's", title != sample_title, f"{title!r} vs sample {sample_title!r}")
        check("pasted part: max size is its own bounding box", maxsize and num(maxsize) == num(dims), f"{maxsize} vs {dims}")
        check("pasted part: it is rev A (no Before/After against the sample)",
              "Nothing to compare yet" in panel(page, "Before / after") and "rev A" in panel(page, "Current code"))

        # 3. Editing the pasted part is an edit of it, not a new part: rev A stays the pasted code.
        go_step1(page); edit(page, CORNERS_EDIT)
        check("unbuilt edit: step-2 badge is grey", "ghost" in badge(page), badge(page))
        click_check(page); to_check(page); shot(page, "3_edit_of_pasted")
        check("edit of the pasted part: compared against the pasted rev A", "edited since rev A" in panel(page, "Current code"))
        check("after Check: step-2 badge is coloured again", badge(page) and "ghost" not in badge(page), badge(page))

        # 4. Clean plate (Ready), then a syntax error: stay on step 1, no Ready (#1).
        go_step1(page); paste(page, clean); click_check(page); t = to_check(page)
        check("control: clean plate checks with no issue cards", "Ready for the shop" in t, flat(t))
        go_step1(page); edit(page, SYNTAX_ERR); click_check(page); wait_idle(page); shot(page, "4_syntax_error")
        err = page.locator(".code-err").inner_text() if page.locator(".code-err").count() else ""
        check("syntax error: stays on step 1", not on_check_screen(page))
        check("syntax error: error shown, says the model is the last good build", "last successful build" in err, flat(err))
        check("syntax error: step-2 badge is grey, not a green 0", "ghost" in badge(page), badge(page))

        # 5. Runtime CadQuery error (bad fillet): same.
        edit(page, RUNTIME_ERR); click_check(page); wait_idle(page); shot(page, "5_runtime_error")
        err = page.locator(".code-err").inner_text() if page.locator(".code-err").count() else ""
        check("runtime error: stays on step 1", not on_check_screen(page))
        check("runtime error: build error shown", bool(err), flat(err))

        # 6. The stepper tab with broken code also stays on step 1.
        page.locator(".stepper button", has_text="Check & fix").click(); wait_idle(page)
        check("stepper tab with broken code: stays on step 1", not on_check_screen(page))

        # 7. Stepper tab with a pasted, unbuilt part: builds and checks it, with no stale result meanwhile (#7).
        paste(page, thin)
        page.locator(".stepper button", has_text="Check & fix").click()
        page.locator("text=What the shop will flag").wait_for(timeout=120_000)
        early = panel(page, "What the shop will flag"); shot(page, "7_right_after_check")
        check("no stale result while the new check runs", "Ready for the shop" not in early, flat(early))
        t = wait_results(page); shot(page, "7_stepper_pasted")
        check("stepper tab with unbuilt paste: checks the pasted code", checked_code(page) == thin)
        check("stepper tab: results are 02_thin_wall's", "wall" in t.lower() and "3 open" in t, flat(t))

        # 8. Open a .py file: a new part named after the file, checked like a paste.
        go_step1(page)
        page.locator("input[type=file]").set_input_files(str(args.parts / "04_small_deep_hole.py"))
        page.wait_for_function("() => document.querySelector('.part-head .name')?.textContent === '04_small_deep_hole'", timeout=120_000)
        check("open .py file: part is named after the file", True)
        click_check(page); t = to_check(page); shot(page, "8_opened_file")
        check("open .py file: its issues are checked", "hole diameter too small" in t.lower(), flat(t))

        # 9. The price is a shop quote at the brief's quantity, with a breakdown.
        def price():
            m = page.locator(".metrics > div", has_text="Price each").first.inner_text()
            return float(re.search(r"\$([\d,.]+)", m).group(1).replace(",", ""))
        p10 = price()
        page.get_by_role("button", name="Breakdown").first.click()
        q = page.locator(".quote").first.inner_text(); shot(page, "9_quote")
        check("quote: breakdown lists programming, setup and material", all(k in q for k in ("Programming", "Setup", "Material")), flat(q))
        check("quote: says what it leaves out", "Not included" in q)
        go_step1(page); page.get_by_role("button", name="Whole part").click()
        page.locator(".field", has_text="Quantity").locator("input").fill("1")
        click_check(page); to_check(page)
        end = time.time() + 60
        while (p1 := price()) == p10 and time.time() < end:   # the re-check runs after the quantity change
            time.sleep(0.5)
        check("quote: a one-off costs more each than a batch of 10", p1 > 2 * p10, f"qty 1 ${p1} vs qty 10 ${p10}")

        # 10. Whole-part checks: two separate bodies are a HIGH card the agent doesn't take.
        go_step1(page); paste(page, clean.rstrip() + "\npart = part.union(cq.Workplane().box(10, 10, 10).translate((100, 0, 0)))\n")
        click_check(page); t = to_check(page); shot(page, "10_two_solids")
        check("two bodies: 'separate solids' card", "2 separate solids" in t, flat(t))
        card = page.locator(".iss", has_text="separate solids").first
        check("two bodies: the agent can't be asked to fix it", card.get_by_role("button", name=re.compile("Ask the agent")).count() == 0
              and "change it in the code by hand" in card.inner_text())

        # 11. Without the user's AI key the review button is off and says why; no fix buttons before a review.
        rev_btn = page.get_by_role("button", name="Review with the validator agent")
        check("no AI key: Review is disabled with the reason", rev_btn.is_disabled()
              and "need your API key" in panel(page, "What the shop will flag"))

        # 12. Export: a Markdown report downloads.
        go_step1(page); paste(page, corners); click_check(page); to_check(page)
        with page.expect_download() as dl:
            page.get_by_role("button", name="report (Markdown)").click()
        md = Path(dl.value.path()).read_text()
        check("export: Markdown report with price and issues", "## Price" in md and "## Issues" in md and "corner" in md.lower(),
              dl.value.suggested_filename)

        # 13. Machinist: a limit set on the form changes the checks; a verdict without a note is recorded on one card.
        page.locator(".seg button", has_text="Machinist").click()
        page.locator(".field", has_text="Min wall (mm)").locator("input").wait_for()
        go_designer = lambda: page.locator(".seg button", has_text="Designer").click()
        go_designer(); go_step1(page); paste(page, (args.parts / "04_small_deep_hole.py").read_text()); click_check(page); to_check(page)
        page.locator(".seg button", has_text="Machinist").click()
        page.locator(".field", has_text="Min drill").locator("input").fill("1")
        page.get_by_role("button", name="Save shop profile").click()
        page.wait_for_function("() => !document.body.innerText.includes('hole diameter too small')", timeout=120_000)
        check("machinist min drill 1 mm: the Ø<3 mm hole card goes away", True)
        flags = page.locator(".panel", has_text="Flags to review").first
        before = int(re.search(r"(\d+) awaiting you", flags.inner_text()).group(1))
        page.locator(".iss").first.click(); page.get_by_role("button", name="Send to designer").click()
        page.wait_for_function(f"() => /{before - 1} awaiting you/.test(document.body.innerText)", timeout=60_000)
        shot(page, "13_machinist")
        check("verdict without a note: that card alone is answered", page.locator(".iss", has_text=re.compile("you confirmed", re.I)).count() == 1)

        # 14. Reload keeps the work: part, shop limit and verdict.
        page.reload(); page.get_by_text("Enter as designer").first.click(); editor(page).wait_for()
        page.wait_for_function("() => document.querySelector('.code textarea')?.value.includes('small') || document.querySelector('.code textarea')?.value.length > 0")
        wait_idle(page)
        check("reload: the part is still the opened one", page.locator(".code textarea").first.input_value()
              == (args.parts / "04_small_deep_hole.py").read_text())
        page.locator(".stepper button", has_text="Check & fix").click(); t = to_check(page)
        check("reload: the shop limit and the verdict are kept", "hole diameter too small" not in t.lower() and "shop confirms" in t.lower(), flat(t))

        # 15. API keys typed into the UI: a key enables the AI buttons; a wrong one fails in red, and the key stays
        # out of saved work and exports.
        page.get_by_role("button", name=re.compile("^API keys")).click()
        fake = "sk-test-" + "x" * 40
        page.locator(".modal .field", has_text="API key").first.locator("input").fill(fake)
        shot(page, "15_keys_dialog")
        page.get_by_role("button", name="Save").click()
        rev_btn = page.get_by_role("button", name="Review with the validator agent")
        check("user key: Review is enabled", rev_btn.is_enabled())
        check("review first: no fix buttons before the validator agent has reviewed",
              page.locator(".iss .card-fix button").count() == 0
              and page.get_by_role("button", name="Fix all with the designer agent").count() == 0)
        rev_btn.click()
        popup = page.locator(".modal.progress")
        popup.wait_for(timeout=10_000); shot(page, "15_progress_popup")
        check("while the agent runs: a popup says so and that it can be closed",
              "Hang tight" in popup.inner_text() and "keeps working" in popup.inner_text(), flat(popup.inner_text()))
        page.get_by_role("button", name="Close and keep working").click()
        check("closing the popup leaves the run going", popup.count() == 0 and page.locator(".status-line.busy").count() == 1)
        page.wait_for_selector(".status-line.err", timeout=120_000); shot(page, "15_bad_key")
        err = page.locator(".status-line.err").inner_text()
        check("user key: a rejected key fails in red, without the key", "rejected your API key" in err and "sk-test" not in err, flat(err))
        stored = page.evaluate("() => JSON.stringify({...localStorage}) + JSON.stringify({...sessionStorage})")
        check("user key: kept for this tab only, not with the saved work",
              fake not in page.evaluate("() => localStorage.getItem('manusense.v1') || ''")
              and fake not in page.evaluate("() => localStorage.getItem('manusense.keys') || ''") and fake in stored)
        with page.expect_download() as dl:
            page.get_by_role("button", name="data (JSON)").click()
        check("user key: not in the JSON export", fake not in Path(dl.value.path()).read_text())

        # 16. Overall verdict, one card per feature with the related findings, targets in mm, the 50:1 wall promoted.
        go_step1(page); paste(page, thin); click_check(page); t = to_check(page); shot(page, "16_grouped")
        check("verdict banner: not ready, with the must-fix count", "Not ready for the shop" in t, flat(t))
        check("one card per feature: related findings folded in", "same feature, also" in t.lower())
        check("the 50:1 wall (W-02) is a card, marked unconfirmed", "wall height / wall thickness" in t.lower() and "unconfirmed" in t.lower())
        check("rule id and must/recommended on designer cards", re.search(r"W-01\.1 · must", t, re.I) is not None)
        go_step1(page); paste(page, (args.parts / "04_small_deep_hole.py").read_text()); click_check(page); t = to_check(page)
        check("ratio cards give a target in mm", "To pass this rule: hole depth ≤ 20 mm" in t, flat(t))

        # 17. Deleting a feature is called out, and fixed cards are listed.
        four = (args.parts / "04_small_deep_hole.py").read_text()
        one_hole = four.replace('\n        .faces(">Z").workplane().center(20, 0).hole(1))', ")")
        assert one_hole != four, "test part 04 changed: update the edit"
        go_step1(page); edit(page, one_hole); click_check(page); t = to_check(page); shot(page, "17_removed")
        check("a removed hole is called out", "1 hole removed since rev A" in t, flat(t))
        check("fixed cards since rev A are listed", "Fixed since rev A" in panel(page, "Before / after"))

        # 18. Syntax errors give the line; the glossary opens.
        go_step1(page); edit(page, SYNTAX_ERR); click_check(page); wait_idle(page)
        check("syntax error names the line", "(line" in page.locator(".code-err").inner_text(), flat(page.locator(".code-err").inner_text()))
        page.get_by_role("button", name="Glossary").click()
        check("glossary opens with plain terms", "Setup / clamp" in page.locator(".modal").inner_text())
        page.get_by_role("button", name="Close").click()

        # 19. Hand-off: an exported check opens with its verdicts and notes.
        paste(page, corners); click_check(page); to_check(page)
        page.locator(".seg button", has_text="Machinist").click(); page.locator(".iss").first.click()
        page.locator(".field", has_text="Note to the designer").locator("textarea").fill("Hand-off note")
        page.get_by_role("button", name="Send to designer").click(); page.wait_for_timeout(1500)
        page.locator(".seg button", has_text="Designer").click()
        with page.expect_download() as dl:
            page.get_by_role("button", name="data (JSON)").click()
        exported = Path(dl.value.path()).with_suffix(".json"); Path(dl.value.path()).rename(exported)
        go_step1(page); page.locator(".seg button", has_text="Machinist").click()   # someone else: start from a sample
        page.locator(".seg button", has_text="Designer").click(); go_step1(page)
        page.locator(".field", has_text="Sample part").locator("select").select_option("sensor_bracket"); wait_idle(page)
        page.locator("input[type=file]").set_input_files(str(exported)); wait_idle(page)
        page.locator(".stepper button", has_text="Check & fix").click(); t = to_check(page); shot(page, "19_handoff")
        check("opened check: the machinist's note is back on its card", "Hand-off note" in t, flat(t))

        # 20. Labels on several faces: "Select all like this" then one label goes on each.
        go_step1(page); paste(page, 'import cadquery as cq\npart = cq.Workplane("XY").box(60, 40, 10)\n')
        page.get_by_role("button", name="Build model").click(); wait_idle(page)
        all_labels = page.locator(".labels").last   # "All labels" (a selected face also lists its own)
        n0 = all_labels.locator(".lab").count()
        box = page.locator(".viewer canvas").first.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        if page.get_by_role("button", name="Select all like this").count():
            page.get_by_role("button", name="Select all like this").click()
            head = page.locator(".sel-head").inner_text()
            page.locator(".opt").first.click(); page.get_by_role("button", name="Add label").click()
            added = all_labels.locator(".lab").count() - n0
            more = int(re.search(r"\+ (\d+) more", head).group(1)) + 1 if "more" in head else 1
            check("select all like this: one label per selected face", added == more and more > 1, f"{head!r}, {added} labels")
        else:
            check("select all like this: a face was picked", False, "the click hit no face")

        # 21. Import settings onto a revision: labels made on the demo part's rev A, matched to rev B by geometry
        # (motor hole unchanged, corner bolt hole moved, sensor hole resized); the brief comes along.
        demo = HERE.parent / "usability" / "demo"
        rev_a, rev_b = (demo / "motor_mount_rev_a.py").read_text(), (demo / "motor_mount_rev_b.py").read_text()
        req = urllib.request.Request(url + "/api/build", data=json.dumps({"code": rev_a, "intents": []}).encode(),
                                     headers={"Content-Type": "application/json"})
        faces = json.loads(urllib.request.urlopen(req).read())["mesh"]["faces"]
        def hole(r):   # a cylinder face of radius r
            return next(f for f in faces if f["fp"]["kind"] == "CYLINDER" and abs(f["fp"]["radius"] - r) < 1e-3)
        intents = [{"id": f"I{k}", "target": {"type": "face", "id": f["id"], "fp": f["fp"]}, "property": "position_fixed",
                    "strictness": "locked", "tolerance": "", "extra": {}, "why": why, "match": "same"}
                   for k, (f, why) in enumerate([(hole(1.7), "motor pattern"), (hole(2.75), "bolt"), (hole(1.0), "sensor")])]
        settings = args.shots or Path(dl.value.path()).parent
        settings.mkdir(parents=True, exist_ok=True)
        sfile = settings / "rev_a-settings.json"
        sfile.write_text(json.dumps({"schema": "manusense-settings/1", "part": "rev A", "intents": intents,
                                     "brief": {"purpose": "Holds a NEMA 17 motor", "quantity": 25, "material": "Aluminum 6061"}}))
        go_step1(page); paste(page, rev_b); page.get_by_role("button", name="Build model").click(); wait_idle(page)
        page.get_by_role("button", name="Import settings…").click()
        page.locator(".modal input[type=file]").set_input_files(str(sfile))
        page.locator(".import-labels").wait_for(timeout=60_000); shot(page, "21_import_preview")
        rows = page.locator(".import-labels .check").all_inner_texts()
        check("import: the unchanged motor hole matches exactly", "exact match" in rows[0].lower(), flat(rows[0]))
        check("import: the moved bolt hole is found but off by default", "moved" in rows[1].lower()
              and not page.locator(".import-labels input").nth(1).is_checked(), flat(rows[1]))
        check("import: the resized sensor hole matches in place", "resized" in rows[2].lower(), flat(rows[2]))
        page.get_by_role("button", name="Import", exact=True).click()
        labels = page.locator(".labels").last.locator(".lab").count()
        page.get_by_role("button", name="Whole part").click()
        purpose = page.locator(".field", has_text="What is the part for").locator("textarea").input_value()
        check("import: two labels and the brief came in", labels == 2 and purpose == "Holds a NEMA 17 motor", f"{labels} labels, {purpose!r}")

        # 22. The demo's settings files (usability/demo/make_settings.py) import cleanly: all 15 labels exact on rev A
        # (two labels on one hole share its face); on rev B the moved frame bolts are found but left out (and named),
        # the bottom datum is the same plane (reshaped: the holes in it moved), the resized sensor hole is kept.
        def import_file(path):
            page.get_by_role("button", name="Import settings…").click()
            page.locator(".modal input[type=file]").set_input_files(str(path))
            page.locator(".modal button", has_text="Import").wait_for(timeout=60_000)
            rows = page.locator(".import-labels .check").all_inner_texts()
            page.get_by_role("button", name="Import", exact=True).click()
            return rows
        go_step1(page); paste(page, rev_a); page.get_by_role("button", name="Build model").click(); wait_idle(page)
        rows = import_file(demo / "motor_mount-settings.json")
        check("demo settings on rev A: 15 labels, all exact", len(rows) == 15 and all("exact match" in r.lower() for r in rows),
              f"{len(rows)} rows")
        click_check(page); t = to_check(page); shot(page, "22_demo_rev_a")
        check("demo settings on rev A: still not ready, checked against the job shop",
              "Not ready for the shop" in t and "Demo job shop" in panel(page, "Current code"), flat(t))
        go_step1(page); paste(page, rev_b); page.get_by_role("button", name="Build model").click(); wait_idle(page)
        rows = import_file(demo / "motor_mount-settings.json")
        moved = [r for r in rows if "moved" in r.lower()]
        check("demo settings on rev B: the 4 frame bolts moved, the rest match (datum: same plane)", len(moved) == 4
              and sum("exact match" in r.lower() or "resized" in r.lower() for r in rows) == 11, f"{len(moved)} moved")
        n = page.locator(".labels").last.locator(".lab").count()
        check("demo settings on rev B: 11 labels imported", n == 11, str(n))
        check("demo settings on rev B: the 4 left behind are named", "4 labels from motor_mount-settings.json not carried over"
              in page.locator(".panel", has_text="Design intent").first.inner_text())
        click_check(page); t = to_check(page); shot(page, "22_demo_rev_b")
        check("demo settings on rev B: ready for the shop", "Ready for the shop" in t, flat(t))

        # 23. Drag and drop a settings file onto the Design intent panel: the import preview opens with it read.
        go_step1(page); paste(page, rev_a); page.get_by_role("button", name="Build model").click(); wait_idle(page)
        page.evaluate("""([name, text]) => {
            const dt = new DataTransfer(); dt.items.add(new File([text], name, { type: 'application/json' }))
            const panel = [...document.querySelectorAll('.panel')].find((p) => p.innerText.includes('DESIGN INTENT') || p.innerText.includes('Design intent'))
            for (const type of ['dragover', 'drop']) panel.dispatchEvent(new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: dt }))
        }""", ["motor_mount-settings.json", (demo / "motor_mount-settings.json").read_text()])
        page.locator(".import-labels").wait_for(timeout=60_000); shot(page, "23_dropped_settings")
        check("drop a settings file on Design intent: preview with 15 labels",
              page.locator(".import-labels .check").count() == 15)
        page.get_by_role("button", name="Cancel").click()

        # 24. Ghosted view: on the closed T-slot (08) the flagged groove is inside the part; the toggle shows it. Every
        # viewer has the toggle (step 1's too).
        go_step1(page); paste(page, (args.parts / "08_undercut.py").read_text()); click_check(page); to_check(page)
        page.get_by_role("button", name="Ghosted").first.click(); page.wait_for_timeout(500); shot(page, "24_ghosted")
        check("ghosted toggle on the check view", page.get_by_role("button", name="Ghosted: on").first.get_attribute("aria-pressed") == "true")
        go_step1(page)
        check("ghosted toggle on step 1's viewer too", page.locator(".viewer .ghost-btn").count() == 1)

        # 25. Switching Label geometry / Whole part doesn't move the tabs (bold active tab used to widen it).
        xs = lambda: page.evaluate("() => [...document.querySelectorAll('.tabs button')].map(b => Math.round(b.getBoundingClientRect().x))")
        before = xs(); page.get_by_role("button", name="Whole part").click(); after = xs()
        page.get_by_role("button", name="Label geometry").click()
        check("intent tabs stay put when switching", before == after == xs(), f"{before} {after}")

        # 26. The cards say where they come from: automatic checks until the validator agent has reviewed this version.
        go_step1(page); paste(page, corners); click_check(page); t = to_check(page)
        check("cards say they're automatic checks, not yet reviewed", "Automatic checks only" in t, flat(t))

        # 27. Round 3 fixes: label ids stay unique after a reload (R3-4); a paste can be a new revision (R3-7); the
        # export's verdict is plain (R3-10); what the shop's tools can't do is a HIGH card (R3-5).
        go_step1(page); paste(page, rev_a); page.get_by_role("button", name="Build model").click(); wait_idle(page)
        import_file(demo / "motor_mount-settings.json"); page.wait_for_timeout(1000)
        page.reload(); page.get_by_text("Enter as designer").first.click(); editor(page).wait_for(); wait_idle(page)
        import_file(demo / "motor_mount-settings.json"); page.wait_for_timeout(1000)
        ids = page.evaluate("() => (JSON.parse(localStorage.getItem('manusense.v1') || '{}').intents || []).map((x) => x.id)")
        check("reload then import again: 15 labels, unique ids (no duplicates, no scrambling)",
              len(ids) == 15 and len(set(ids)) == 15, f"{len(ids)} labels, {len(set(ids))} ids")
        page.once("dialog", lambda d: d.accept())   # "Is the pasted code a new revision of …?" → yes
        paste(page, rev_b); page.get_by_role("button", name="Build model").click(); wait_idle(page)
        click_check(page); t = to_check(page); page.wait_for_timeout(1500); shot(page, "27_revision")
        ba = panel(page, "Before / after")
        check("paste as a new revision: labels kept, Before/After against rev A", page.locator(".labels.mini-labels .lab").count() > 0
              and "Fixed since rev A" in ba, flat(ba))
        with page.expect_download() as dl:
            page.get_by_role("button", name="report (Markdown)").click()
        md = Path(dl.value.path()).read_text()
        check("export: plain verdict and review status, no internal status names",
              "**Verdict:** Ready for the shop" in md and "Automatic checks only" in md and "blocked_on_user" not in md, md[:200])
        go_step1(page); paste(page, (args.parts / "03_deep_narrow_pocket.py").read_text()); click_check(page); t = to_check(page)
        check("deep slot: 'no end mill reaches' is a HIGH card, the verdict says not ready",
              "No end mill in the shop reaches this deep" in t and "Not ready for the shop" in t, flat(t))

        # 28. Saved work whose code came from an agent change in an earlier session: a quiet line with its time, not
        # the "the agent changed your code" box (it read as a fix nobody had asked for).
        before_code = (args.parts / "01_sharp_corners.py").read_text()
        after_code = before_code.replace("import cadquery as cq", "import cadquery as cq\n# changed by the agent")
        saved = {"code": after_code, "originalCode": before_code, "sampleKey": "custom-9", "partName": "", "intents": [],
                 "brief": {}, "verdicts": {}, "thread": {}, "shop": {}, "shopSaved": False,
                 "aiLog": [{"id": "AI-2", "kind": "fix", "card": "ISS-001 · corners", "before": before_code, "after": after_code,
                            "proposal": None, "at": "2026-12-01T19:05:00Z", "undone": False, "session": "earlier"}]}
        p2 = browser.new_context(viewport={"width": 1600, "height": 1000}).new_page()
        p2.add_init_script(f"localStorage.setItem('manusense.v1', {json.dumps(json.dumps(saved))})")
        p2.goto(url); p2.get_by_text("Enter as designer").first.click()
        p2.locator(".code:not(.readonly) textarea").wait_for(); p2.wait_for_timeout(2500)
        p2.locator(".stepper button", has_text="Check & fix").click(); p2.locator("text=What the shop will flag").wait_for(timeout=120_000)
        p2.wait_for_timeout(3000); t = p2.locator(".panel", has_text="What the shop will flag").first.inner_text()
        check("restored earlier agent change: a quiet line, not the full box",
              "includes an earlier agent change: AI-2" in t and "the agent changed your code" not in t, flat(t[-160:]))
        p2.close()

        browser.close()
finally:
    if proc:
        proc.terminate()

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
