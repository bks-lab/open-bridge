# SPDX-License-Identifier: MIT
"""Browser smoke test of the cockpit demo on the website (docs/cockpit-demo/).

A headless Chromium opens the demo, clicks every tab of the page bar (and every page behind the
More menu, should the bar fold), in English and in German, and fails on a console error or warning,
an uncaught exception, a failed request or an HTTP error. It proves what the node suites cannot:
that every page of the real modules mounts in a real browser without throwing.

Needs the Python package `playwright` and its Chromium (`python -m playwright install chromium`).
Without them the test skips; with COCKPIT_DEMO_SMOKE=require (set in CI) it fails instead, so the
CI job cannot go green by skipping.
"""
from __future__ import annotations

import functools
import http.server
import os
import re
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
REQUIRED = os.environ.get("COCKPIT_DEMO_SMOKE") == "require"

try:
    from playwright.sync_api import TimeoutError as PageTimeout, sync_playwright
except ImportError:  # pragma: no cover - depends on the machine
    if REQUIRED:
        raise
    pytest.skip("playwright is not installed", allow_module_level=True)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401 - the test output stays readable
        pass


class _Server(http.server.ThreadingHTTPServer):
    # the page loads some 40 modules at once; the default backlog of 5 resets connections on macOS
    request_queue_size = 128
    daemon_threads = True


@pytest.fixture(scope="module")
def base_url():
    """docs/ over HTTP (ES modules do not load from file://), so ../assets resolves as on Pages."""
    srv = _Server(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(DOCS)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/cockpit-demo/index.html"
    srv.shutdown()
    srv.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # pragma: no cover - depends on the machine
            if REQUIRED:
                raise
            pytest.skip(f"no Chromium for playwright: {exc}")
        yield b
        b.close()


def _watch(page, problems: list[str], where: list[str]):
    """Record every sign of a broken page, tagged with the page that was open at the time."""
    at = lambda: where[0]  # noqa: E731
    page.on("console", lambda m: m.type in ("error", "warning") and problems.append(f"{at()}: console.{m.type}: {m.text}"))
    page.on("pageerror", lambda e: problems.append(f"{at()}: uncaught: {e}"))
    page.on("requestfailed", lambda r: problems.append(f"{at()}: request failed: {r.url} ({r.failure})"))
    page.on("response", lambda r: r.status >= 400 and problems.append(f"{at()}: HTTP {r.status}: {r.url}"))


def _steady(page):
    """Wait until the page bar holds still: its tabs come with the state and fold behind More only after a
    measure, so a tab read or clicked before that may be gone a moment later (two reads 200 ms apart agree)."""
    page.wait_for_function(
        "() => { const sig = [...document.querySelectorAll('.pagebar-tabs > [role=tab]')].map(t => t.textContent).join('|');"
        " const same = sig !== '' && window.__barSig === sig; window.__barSig = sig;"
        " return same && document.fonts.status === 'loaded' }",
        polling=200,
    )


# a tab with pages under it (a folder) carries a menu and stands one level deeper than a plain one
BAR_TABS = ".pagebar-tabs > [role=tab], .pagebar-tabs > .ptab-folder > [role=tab]"


def _open(page, tab, label: str):
    tab.click()
    page.wait_for_function(
        "label => [...document.querySelectorAll('.pagebar-tabs [role=tab][aria-selected=true]')]"
        ".some(t => t.textContent.includes(label))",
        arg=label,
    )
    page.wait_for_function("() => (document.getElementById('main')?.textContent ?? '').trim().length > 0")
    page.wait_for_timeout(250)  # an effect that fails after the first paint still reports in time


# without Work through the live sessions and the task check are pages of their own, under the Chat and the Files
@pytest.mark.parametrize("flow", ["", "&flow=0"], ids=["flow", "no-flow"])
@pytest.mark.parametrize("lang", ["en", "de"])
def test_every_demo_page_opens_without_console_errors(base_url, browser, lang, flow):
    problems: list[str] = []
    where = ["load"]
    # wide, so every tab stands in the bar; a fold behind More is still walked below
    ctx = browser.new_context(viewport={"width": 2400, "height": 1200})
    page = ctx.new_page()
    _watch(page, problems, where)
    page.goto(f"{base_url}?lang={lang}{flow}")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    _steady(page)

    tabs = page.locator(BAR_TABS)
    under = 0
    labels = [tabs.nth(i).locator("span").first.inner_text().strip() for i in range(tabs.count())]
    page.set_default_timeout(10_000)
    try:
        for i, label in enumerate(labels):
            where[0] = label
            _open(page, tabs.nth(i), label)
            places = page.locator("#main .folderbar button")
            for n in range(places.count()):
                where[0] = f"{label}, place {n}"
                places.nth(n).click()
                page.wait_for_function("n => document.querySelectorAll('#main .folderbar button')[n]?.getAttribute('aria-current') === 'page'", arg=n)
                page.wait_for_timeout(250)
                under += n > 0
    except PageTimeout:
        pytest.fail(f"page {where[0]!r} did not render\n" + "\n".join(problems))

    more = page.locator(".ptab-more > [role=tab]")
    if more.count():
        more.click()
        hidden = [x.locator("span").first.inner_text().strip() for x in page.locator(".more-menu [role=menuitem]").all()]
        page.keyboard.press("Escape")
        for label in hidden:
            where[0] = label
            more.click()
            page.locator(".more-menu [role=menuitem]", has_text=label).first.click()
            page.wait_for_function("() => (document.getElementById('main')?.textContent ?? '').trim().length > 0")
            page.wait_for_timeout(250)
        labels += hidden
    ctx.close()

    # the mock profile carries the fixed tabs plus its pages; fewer means the bar itself broke
    assert len(labels) >= 8, labels
    # Conversations and Traffic under Bridges, without Work through also Sessions and Check tasks
    assert under >= (4 if flow else 2), under
    assert len(set(labels)) == len(labels), labels
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("lang", ["en", "de"])
def test_every_start_page_view_mounts_without_console_errors(base_url, browser, lang):
    # the five views of the start page (overview, bridge, tiles, list, focus) are separate components; a view
    # only mounts once chosen in Settings, so the walk over the tabs above never reaches four of them
    problems: list[str] = []
    where = ["load"]
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = ctx.new_page()
    _watch(page, problems, where)
    page.goto(f"{base_url}?lang={lang}")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    start = page.locator(".pagebar-tabs > [role=tab]").first
    word = re.compile("Settings|Einstellungen")

    def open_settings():
        _steady(page)
        bar = page.locator(".pagebar-tabs > [role=tab]").filter(has_text=word)
        if bar.count():
            bar.first.click()
            return
        page.locator(".ptab-more > [role=tab]").click()
        page.locator(".more-menu [role=menuitem]").filter(has_text=word).first.click()

    shown = []
    for i in range(5):
        where[0] = f"view {i}"
        open_settings()
        opts = page.locator(".view-opt")
        opts.first.wait_for()
        assert opts.count() == 5, opts.count()
        opts.nth(i).click()
        page.wait_for_timeout(200)
        start.click()
        page.wait_for_function("() => (document.getElementById('main')?.textContent ?? '').trim().length > 0")
        page.wait_for_timeout(250)
        shown.append(page.locator("#main .home, #main .hl, #main .fx, #main .stage").count())
    ctx.close()
    assert all(shown), shown
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("lang", ["en", "de"])
def test_the_demo_opens_the_files_tab_once_where_the_config_names_the_files_view(base_url, browser, lang):
    # ?work=files and ?focus_to_files=1 stand for cockpit.work_view: files and cockpit.focus_to_files: true; since
    # round 6c the files are a tab of their own: the work tab's first visit lands there once (logic.js filesMoved)
    problems: list[str] = []
    where = ["files"]
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = ctx.new_page()
    _watch(page, problems, where)
    page.goto(f"{base_url}?lang={lang}&work=files&focus_to_files=1")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    # the first visit has settled (its first state moved the files and wrote the work tab's view): a write after the
    # clear below would otherwise leave the reload a remembered view, the way a slower first state did
    page.wait_for_function("() => window.localStorage.getItem('bridge-cockpit.workTab') !== null")
    # a fresh browser that was on the work tab: nothing else remembered, nothing seen; the reload keeps the page
    page.evaluate("() => { window.localStorage.clear(); window.localStorage.setItem('bridge-cockpit.page', 'briefing') }")
    page.reload()
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    files_tab = page.locator(BAR_TABS).filter(has_text=re.compile("^(Files|Akten)"))
    assert files_tab.count() == 1
    page.wait_for_selector("#main .dz-side")
    assert files_tab.first.get_attribute("aria-selected") == "true"
    page.wait_for_timeout(250)

    # once only: the work tab now shows its own view, also after a reload, the config unchanged
    where[0] = "work tab after"
    for reload in (False, True):
        if reload:
            page.reload()
            page.wait_for_selector(".pagebar-tabs [role=tab]")
        page.locator(".pagebar-tabs > [role=tab]").nth(1).click()   # the work tab stands right after Start
        page.wait_for_function("() => (document.getElementById('main')?.textContent ?? '').trim().length > 0")
        page.wait_for_timeout(250)
        assert page.locator("#main .dz-side").count() == 0
        assert page.locator("#main .dz").count() == 0

    # the focus of the start page, walked with its bar to the end, leads on into the files view (focus_to_files)
    where[0] = "focus to files"
    word = re.compile("Settings|Einstellungen")
    bar = page.locator(".pagebar-tabs > [role=tab]").filter(has_text=word)
    if bar.count():
        bar.first.click()
    else:
        page.locator(".ptab-more > [role=tab]").click()
        page.locator(".more-menu [role=menuitem]").filter(has_text=word).first.click()
    page.locator(".view-opt").nth(4).click()   # areas, bridge, tiles, list, focus
    page.locator(".pagebar-tabs > [role=tab]").first.click()
    page.wait_for_selector("#main .fx .fx-work")
    onward = page.locator("#main .fx-work button").filter(has_text=re.compile("Continue with the files|Weiter mit den Akten"))
    for _ in range(40):
        if onward.count():
            break
        page.locator("#main .fx-work .next-up-go button").click()
        page.wait_for_timeout(50)
    onward.first.click()
    page.wait_for_selector("#main .dz .fx-hero")   # the walk, not the search start
    page.wait_for_timeout(250)
    ctx.close()
    assert not problems, "\n".join(problems)


def test_area_name_opens_the_files_for_this_visit_only(base_url, browser):
    """A click on an area's name in the overview opens its files with the filter set; the view the work tab
    opens on (kept in the browser) stays as it was"""
    problems: list[str] = []
    where = ["overview"]
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = ctx.new_page()
    _watch(page, problems, where)
    page.goto(f"{base_url}?lang=en")
    # a fresh cockpit starts with the bridge; this test reads the overview, the first view of the start page
    page.wait_for_selector(".pagebar-tabs > [role=tab]")
    word = re.compile("Settings|Einstellungen")
    bar = page.locator(".pagebar-tabs > [role=tab]").filter(has_text=word)
    if bar.count():
        bar.first.click()
    else:
        page.locator(".ptab-more > [role=tab]").click()
        page.locator(".more-menu [role=menuitem]").filter(has_text=word).first.click()
    page.locator(".view-opt").nth(0).click()   # areas, bridge, tiles, list, focus
    page.locator(".pagebar-tabs > [role=tab]").first.click()
    page.wait_for_selector(".desk .home-area-pick")
    before = page.evaluate("() => localStorage.getItem('bridge-cockpit.workTab')")
    page.locator("tbody .home-area-pick").nth(1).click()
    page.wait_for_selector(".dz")
    assert page.locator(".area-bar").count() == 1
    assert page.evaluate("() => localStorage.getItem('bridge-cockpit.workTab')") == before
    ctx.close()
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("lang", ["en", "de"])
@pytest.mark.parametrize("width", [1680, 1280, 900])
def test_work_through_opens_as_a_view_of_the_work_tab_and_walks_its_points(base_url, browser, lang, width):
    """?work=flow stands for cockpit.work_view: flow. The view shows its left column (a select on a narrow screen) and
    the overview of all points; a theme entered, two points ticked, a point opened with its card, the Activity tab under
    it, the walk bar, back to the overview and a batch planned: no console error on the way. Down to 1180px the right
    column (what you can do, the fields) stands beside the middle"""
    problems: list[str] = []
    where = ["flow"]
    ctx = browser.new_context(viewport={"width": width, "height": 1000})
    page = ctx.new_page()
    _watch(page, problems, where)
    page.goto(f"{base_url}?lang={lang}&work=flow")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    page.evaluate("() => window.localStorage.clear()")
    page.reload()
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.locator(".pagebar-tabs > [role=tab]").nth(1).click()
    page.wait_for_selector("#main .flow-grid .flow-overview")
    assert page.locator("#main .flow-tabs").count() == 0
    where[0] = "a theme"
    if width > 960:
        page.locator("#main .flow-side-item:not(.is-all)").first.click()
    else:
        page.locator("#main .flow-side-select select").select_option(index=1)
    page.wait_for_selector("#main .flow-overview .flow-ov-pick")
    where[0] = "two ticked"
    page.locator("#main .flow-overview .flow-ov-row .flow-ov-pick").nth(0).check()
    page.locator("#main .flow-overview .flow-ov-row .flow-ov-pick").nth(1).check()
    # the boxes stand in the middle only (round 5: the left column lists no point)
    assert page.locator("#main .flow-overview .flow-ov-row .flow-ov-pick:checked").count() == 2
    assert page.locator("#main .flow-side .flow-pt").count() == 0
    where[0] = "a point"
    page.locator("#main .flow-ov-open").first.click()
    page.wait_for_selector("#main .flow-card .fx-hero")
    assert page.locator("#main .flow-walk .dz-walk").count() == 1
    assert page.locator("#main .flow-picked-line").count() == 1
    page.locator("#main .flow-ptabs [role=tab][data-tab=activity]").click()
    page.wait_for_selector("#main .flow-act")
    page.wait_for_timeout(200)
    if width >= 1280:
        card = page.locator("#main .flow-main").bounding_box()
        aside = page.locator("#main .flow-aside").bounding_box()
        assert aside["x"] >= card["x"] + card["width"], "the right column stands beside the middle"
    where[0] = "the overview"
    page.locator("#main .flow-back").click()
    page.wait_for_selector("#main .flow-overview")
    page.locator("#main .flow-ov-verbs .btn-primary").click()
    page.wait_for_selector("#main .flow-list-confirm")
    page.wait_for_timeout(250)
    ctx.close()
    assert not problems, "\n".join(problems)


# the demo's question about a task whose Activity holds every kind of row (mock.js: an inbox row naming a task reads
# that task's feed); its title in the page's language comes from the demo's own words
REPORT_KEY = "inbox:20261009-0900-review-demo-a1b2"
TITLE_OF = """async key => {
  const lang = new URLSearchParams(location.search).get('lang') || 'en'
  const t = (await import('./mock.js')).createMockTransport({ lang, latency: 0 })
  const state = (await t.get('/api/state')).data
  return state.model.sections.flatMap(x => x.rows).find(r => r.key === key).title
}"""


def _open_report_point(page, base_url, lang):
    """Work through on a clean page, at the level of all themes: the demo's question about its task open"""
    page.goto(f"{base_url}?lang={lang}&work=flow")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    page.evaluate("() => window.localStorage.clear()")
    page.reload()
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.locator(".pagebar-tabs > [role=tab]").nth(1).click()
    page.wait_for_selector("#main .flow-grid .flow-overview .flow-ov-open")
    page.locator("#main .flow-ov-open", has_text=page.evaluate(TITLE_OF, REPORT_KEY)).click()
    page.wait_for_selector("#main .flow-card .fx-hero")


@pytest.mark.parametrize("lang", ["en", "de"])
@pytest.mark.parametrize("width", [1680, 900])
def test_an_open_point_has_its_tabs_its_activity_its_fields_and_the_instruction_line(base_url, browser, lang, width):
    """Round 3 of Work through. The card carries content only (no verbs in it); the verbs and the fields stand in the
    right column, without a Status field. Under the card the tabs, Description first; Activity filtered to Documents
    shows only document rows, each a link that opens in a new tab; the tab chosen stays on the next point. The
    instruction line turns a sentence into a plan: Change gives the sentence back, Discard drops the plan, Run runs it
    and leaves one undo under the line. No console error on the way"""
    problems: list[str] = []
    where = ["a point"]
    ctx = browser.new_context(viewport={"width": width, "height": 1000})
    page = ctx.new_page()
    _watch(page, problems, where)
    _open_report_point(page, base_url, lang)
    assert page.locator("#main .flow-card .verbbar").count() == 0, "the card carries no verbs"
    assert page.locator("#main .flow-aside .flow-can .verbbar.is-stack").count() == 1
    assert page.locator("#main .flow-aside .flow-meta [data-field=who]").count() == 1
    assert page.locator("#main .flow-aside .flow-meta [data-field=status]").count() == 0
    tabs = page.locator("#main .flow-ptabs [role=tab]")
    assert tabs.count() >= 2
    assert tabs.first.get_attribute("data-tab") == "desc" and tabs.first.get_attribute("aria-selected") == "true"
    where[0] = "activity"
    page.locator("#main .flow-ptabs [role=tab][data-tab=activity]").click()
    page.wait_for_selector("#main .flow-act-rows .flow-act-row")
    page.locator("#main .flow-act-filters .seg-btn").nth(2).click()
    page.wait_for_selector("#main .flow-act-rows .flow-act-row.is-doc")
    assert page.locator("#main .flow-act-rows .flow-act-row").count() == page.locator("#main .flow-act-rows .flow-act-row.is-doc").count()
    link = page.locator("#main .flow-act-rows .flow-act-links a").first
    assert link.get_attribute("target") == "_blank" and link.get_attribute("href")
    where[0] = "the next point"
    page.locator("#main .flow-walk .dz-walk button").last.click()
    page.wait_for_timeout(200)
    assert page.locator("#main .flow-ptabs [role=tab][data-tab=activity]").get_attribute("aria-selected") == "true"
    where[0] = "the instruction line"
    sentence = "done"                       # the demo reads its verbs in either language
    box = page.locator("#main #flow-instruct-text")
    box.fill(sentence)
    page.locator("#main .flow-instruct-row button").click()
    page.wait_for_selector("#main .flow-instruct-plan .flow-instruct-step")
    acts = page.locator("#main .flow-instruct-plan .verbbar-acts button")
    assert acts.count() == 3
    acts.nth(1).click()
    page.wait_for_timeout(100)
    assert page.locator("#main .flow-instruct-plan").count() == 0 and box.input_value() == sentence
    page.locator("#main .flow-instruct-row button").click()
    page.wait_for_selector("#main .flow-instruct-plan")
    page.locator("#main .flow-instruct-plan .verbbar-acts button").nth(2).click()
    page.wait_for_timeout(100)
    assert page.locator("#main .flow-instruct-plan").count() == 0
    box.fill(sentence)
    page.locator("#main .flow-instruct-row button").click()
    page.wait_for_selector("#main .flow-instruct-plan")
    page.locator("#main .flow-instruct-plan .verbbar-acts .btn-primary").click()
    page.wait_for_selector("#main .flow-instruct-done button")
    page.wait_for_timeout(250)
    ctx.close()
    assert not problems, "\n".join(problems)


def test_a_note_and_an_attached_document_land_in_the_activity_of_the_point(base_url, browser):
    """The foot of Activity: a note goes out through the verb note and stands as a note row; a file picked is attached
    to the task's deliverables and stands as a document row marked attached, with its link"""
    problems: list[str] = []
    where = ["activity"]
    ctx = browser.new_context(viewport={"width": 1680, "height": 1000})
    page = ctx.new_page()
    _watch(page, problems, where)
    _open_report_point(page, base_url, "en")
    page.locator("#main .flow-ptabs [role=tab][data-tab=activity]").click()
    page.wait_for_selector("#main .flow-act-rows .flow-act-row")
    page.locator("#main .flow-act-filters .seg-btn").nth(1).click()
    notes = page.locator("#main .flow-act-rows .flow-act-row").count()
    page.locator("#main .flow-act-note").fill("Checked the outline, fine")
    page.locator("#main .flow-act-noteform button").click()
    page.wait_for_function(f"() => document.querySelectorAll('#main .flow-act-rows .flow-act-row').length > {notes}")
    assert page.locator("#main .flow-act-rows", has_text="Checked the outline, fine").count() == 1
    page.locator("#main .flow-act-filters .seg-btn").nth(2).click()
    page.locator("#main .flow-act-file").set_input_files(
        files=[{"name": "notes for review.txt", "mimeType": "text/plain", "buffer": b"invented notes\n"}])
    page.wait_for_selector("#main .flow-act-rows a:has-text('notes for review.txt')")
    page.wait_for_timeout(250)
    ctx.close()
    assert not problems, "\n".join(problems)


def test_a_batch_of_the_work_through_overview_says_itself_in_one_toast_with_one_undo(base_url, browser):
    """A batch confirmed in the overview of Work through: the server's note of each step lands in the notes, never as a
    toast of its own; one toast says the batch, and the batch has one undo, in the overview's line (not in the toast)"""
    ctx = browser.new_context(viewport={"width": 1680, "height": 1000})
    page = ctx.new_page()
    page.goto(f"{base_url}?lang=en&work=flow")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    page.evaluate("() => window.localStorage.clear()")
    page.reload()
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.locator(".pagebar-tabs > [role=tab]").nth(1).click()
    page.wait_for_selector("#main .flow-grid .flow-overview")
    # the batch bar stands once a row is ticked: Tick the suggestions is a link in the hint line
    page.locator("#main .flow-ov-hint .flow-ov-tick").click()
    page.locator("#main .flow-ov-bar.is-ticked .flow-ov-verbs .btn-primary").click()
    page.wait_for_selector("#main .flow-list-confirm")
    page.locator("#main .flow-list-confirm .btn-primary").click()
    page.wait_for_selector("#main .flow-list-done")
    page.wait_for_timeout(600)
    toasts = page.locator(".toast .toast-text").all_text_contents()
    # the demo's note of each step (mock.js MOCK_NOTES), or the verb's name where it has none
    steps = [t for t in toasts if re.match(r"Mock: (settle|later|shelve|do_it|decided|put off|shelved|an agent starts on it)\b", t)]
    undos = page.locator(".toast button", has_text="Undo").count() + page.locator("#main button", has_text="Undo the batch").count()
    ctx.close()
    assert not steps, toasts
    assert undos == 1


# the scroller of an element: its nearest ancestor that scrolls (the page column of the cockpit)
LAYOUT = """() => {
  const scroller = el => { for (let n = el.parentElement; n; n = n.parentElement) { const o = getComputedStyle(n).overflowY
    if ((o === 'auto' || o === 'scroll') && n.scrollHeight > n.clientHeight) return n } return document.scrollingElement }
  const aside = document.querySelector('#main .flow-aside')
  const s = scroller(aside)
  s.scrollTop = s.scrollHeight
  const box = el => el.getBoundingClientRect()
  const sb = box(s), ab = box(aside), head = box(aside.querySelector('.flow-can > h3')), first = box(aside.querySelector('.flow-can .btn'))
  return { scrolled: s.scrollTop, top: sb.top, bottom: Math.min(sb.bottom, innerHeight), aside: [ab.top, ab.bottom], head: head.top, first: first.bottom }
}"""


@pytest.mark.parametrize("size", [(1680, 1000), (1280, 900)])
def test_the_right_column_stays_whole_and_an_asking_point_keeps_its_tabs_in_view(base_url, browser, size):
    """Round 3 after review. A point whose tab asks holds one set of answers on its card (the guide folded), so the tabs
    under it start in view. With Activity open and the middle scrolled to its end, the right column stays inside the
    scroller: What you can do whole on top, its first button in view, the column's foot not cut"""
    w, h = size
    problems: list[str] = []
    where = ["an asking point"]
    ctx = browser.new_context(viewport={"width": w, "height": h})
    page = ctx.new_page()
    _watch(page, problems, where)
    page.goto(f"{base_url}?lang=de&work=flow")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    page.evaluate("() => window.localStorage.clear()")
    page.reload()
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.locator(".pagebar-tabs > [role=tab]").nth(1).click()
    page.wait_for_selector("#main .flow-grid .flow-overview .flow-ov-open")
    # a check-in stands on top and answers on its card; the demo's first point whose tab asks comes under it
    page.locator("#main .flow-ov-open", has_text="Einstiegsanleitung").first.click()
    page.wait_for_selector("#main .flow-card .reply-btns")
    page.wait_for_timeout(200)
    bar = page.locator("#main .flow-ptabs-bar").bounding_box()
    assert bar["y"] + bar["height"] <= h, f"the tabs under the card start below the fold: {bar}"
    where[0] = "the right column"
    _open_report_point(page, base_url, "de")
    page.locator("#main .flow-ptabs [role=tab][data-tab=activity]").click()
    page.wait_for_selector("#main .flow-act-rows .flow-act-row")
    page.wait_for_timeout(200)
    got = page.evaluate(LAYOUT)
    page.wait_for_timeout(100)
    got = page.evaluate(LAYOUT)
    ctx.close()
    assert got["scrolled"] > 0, got
    assert got["head"] >= got["top"] - 0.5, f"What you can do is cut at the top: {got}"
    assert got["aside"][0] >= got["top"] - 0.5 and got["aside"][1] <= got["bottom"] + 0.5, f"the right column leaves the scroller: {got}"
    assert got["first"] <= got["bottom"], got
    assert not problems, "\n".join(problems)


# what runs past the right edge of the check-off block, by name; empty while nothing does
CO_OVER = """() => { const c = document.querySelector('.co'); if (c.scrollWidth <= c.clientWidth + 1) return []
  const right = c.getBoundingClientRect().right
  return [`${c.scrollWidth} in ${c.clientWidth}`, ...[...c.querySelectorAll('*')].filter(e => e.getBoundingClientRect().right > right + 1)
    .map(e => `${e.tagName}.${e.className} ${Math.round(e.getBoundingClientRect().right - right)}`)] }"""


@pytest.mark.parametrize("width", [390, 1500])
def test_the_check_off_block_books_what_is_not_left_out(base_url, browser, width):
    """?checkoff=1 adds the check-off page: a point left out stays, the others are booked by one button; Record
    leads into the task and back to the same block; nothing runs past the screen on a phone"""
    problems: list[str] = []
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    page = ctx.new_page()
    _watch(page, problems, ["checkoff"])
    page.goto(f"{base_url}?lang=en&checkoff=1")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    _steady(page)
    tab = page.locator(".pagebar-tabs [role=tab]", has_text="Check off")
    if tab.count():
        tab.first.click()
    else:
        page.locator(".ptab-more > [role=tab]").click()
        page.locator(".more-menu [role=menuitem]", has_text="Check off").first.click()
    page.wait_for_selector("#main .co-point")
    assert page.evaluate(CO_OVER) == []
    page.locator(".co-title").first.click()
    assert page.locator(".co-facts").count() == 1
    # the chat bar: words become the answer, a question is answered in the point, and no chat window opens
    bar = page.locator(".co-own input")
    bar.fill("Ben has it, ask again in January")
    bar.press("Enter")
    assert "Ben has it" in page.locator(".co-words").inner_text()
    bar.fill("What is still open here?")
    bar.press("Enter")
    page.wait_for_selector(".co-chat .qmeta")
    assert page.locator(".tabview").count() == 0
    assert page.evaluate(CO_OVER) == []
    if shot := os.environ.get("SMOKE_SHOT"):
        page.screenshot(path=f"{shot}-{width}.png")
    page.locator(".co-point").first.get_by_role("button", name="Record").click()
    page.locator(".flow-back").first.click()
    page.wait_for_selector("#main .co-point")
    page.locator(".co > .co-say input").fill("2 leave out")
    page.locator(".co > .co-say button").click()
    page.get_by_role("button", name="Fine, book 3").click()
    page.wait_for_selector(".co-last")
    assert page.locator(".co-point").count() == 1
    assert "Vendor quote" in page.locator(".co-point").inner_text()
    ctx.close()
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("width", [1400, 900])
def test_the_taskboard_panel_closes_and_leaves_the_right_columns_in_view(base_url, browser, width):
    """?taskboard=1 adds the taskboard page. A card opens its panel; the Close button is the element under its own
    centre (not the page bar over it) and closes the panel; a click beside the cards closes it too. On a wide screen
    the board makes room, so the right column stays beside the open panel. A wait whose look-again day has passed
    stands in Me again"""
    problems: list[str] = []
    where = ["taskboard"]
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    page = ctx.new_page()
    _watch(page, problems, where)
    page.goto(f"{base_url}?lang=de&taskboard=1")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    _steady(page)
    tab = page.locator(".pagebar-tabs [role=tab]", has_text="Taskboard")
    if tab.count():
        tab.first.click()
    else:
        page.locator(".ptab-more > [role=tab]").click()
        page.locator(".more-menu [role=menuitem]", has_text="Taskboard").first.click()
    page.wait_for_selector("#main .tb-board")

    assert page.locator(".tb-col-me .tb-card", has_text="Vendor quote").count() == 1, "a passed look-again day is back in Me"
    assert page.locator(".tb-col-waiting .tb-card", has_text="Tunnels").count() == 1

    page.locator(".tb-col-me .tb-card").first.click()
    page.wait_for_selector(".tb-side")
    close = page.locator(".tb-side .tb-side-head button")
    box = close.bounding_box()
    hit = page.evaluate(
        "([x, y]) => !!document.elementFromPoint(x, y)?.closest('.tb-side-head')",
        [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2],
    )
    assert hit, "the Close button is covered"
    if width > 1100:
        side = page.locator(".tb-side").bounding_box()
        right = page.locator(".tb-col-review").bounding_box()
        assert right["x"] + right["width"] <= side["x"], "the open panel covers the right column"
    close.click()
    assert page.locator(".tb-side").count() == 0

    page.locator(".tb-col-me .tb-card").first.click()
    page.wait_for_selector(".tb-side")
    page.locator(".tb-col-sub").first.click()
    assert page.locator(".tb-side").count() == 0, "a click beside the cards closes the panel"
    ctx.close()
    assert not problems, "\n".join(problems)


def test_the_taskboard_opens_the_whole_record_on_its_own_page(base_url, browser):
    """The panel of a card leads on to the whole record: Whole record shows it in place of the board, on the taskboard
    page itself (the page tab stays, no other tab opens), with the card, its tabs and the right column. Back to the
    tasks brings the board back with the same card's panel open"""
    problems: list[str] = []
    where = ["taskboard record"]
    ctx = browser.new_context(viewport={"width": 1400, "height": 900})
    page = ctx.new_page()
    _watch(page, problems, where)
    page.goto(f"{base_url}?lang=de&taskboard=1")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    _steady(page)
    tab = page.locator(".pagebar-tabs [role=tab]", has_text="Taskboard")
    if tab.count():
        tab.first.click()
    else:
        page.locator(".ptab-more > [role=tab]").click()
        page.locator(".more-menu [role=menuitem]", has_text="Taskboard").first.click()
    page.wait_for_selector("#main .tb-board")
    url = page.url

    page.locator(".tb-card", has_text="Onboarding guide").first.click()
    page.wait_for_selector(".tb-side")
    page.locator(".tb-side button", has_text="Ganze Akte").click()
    page.wait_for_selector("#main .tb-record .flow-card")
    assert page.locator("#main .tb-board").count() == 0, "the record stands in place of the board"
    assert page.locator(".tb-side").count() == 0, "the panel gives way to the record"
    assert page.locator("#main .tb-record .flow-ptabs [role=tab]").count() >= 2, "the record shows its tabs"
    assert page.locator("#main .tb-record .flow-aside").count() == 1, "the record shows what you can do"
    assert page.url == url, "the record opens on the taskboard page itself"

    page.locator("#main .tb-record .flow-back", has_text="Zurück zu den Aufgaben").click()
    page.wait_for_selector("#main .tb-board")
    assert page.locator("#main .tb-record").count() == 0
    side = page.locator(".tb-side .tb-side-title")
    assert side.count() == 1 and "Onboarding guide" in side.inner_text(), "back on the board, the same card's panel is open"
    ctx.close()
    assert not problems, "\n".join(problems)


def test_the_taskboard_page_keeps_the_board_on_top_and_what_is_not_started_closed(base_url, browser):
    """On a page of taskboards the work page's triage bar and task check stay away, so the columns start right under
    the page head. A backlog task that asks nothing now waits in a closed band under the columns, a click opens it.
    A step that is yours with someone stands in Me and says with whom"""
    problems: list[str] = []
    where = ["taskboard focus"]
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    _watch(page, problems, where)
    page.goto(f"{base_url}?lang=de&taskboard=1")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    page.set_default_timeout(10_000)
    _steady(page)
    tab = page.locator(".pagebar-tabs [role=tab]", has_text="Taskboard")
    if tab.count():
        tab.first.click()
    else:
        page.locator(".ptab-more > [role=tab]").click()
        page.locator(".more-menu [role=menuitem]", has_text="Taskboard").first.click()
    page.wait_for_selector("#main .tb-board")

    assert page.locator("#main .tri-bar").count() == 0, "no triage bar over the taskboard"
    assert page.locator("#main .review-strip").count() == 0, "no task check over the taskboard"
    top = page.locator("#main .tb-board").bounding_box()["y"]
    assert top < 300, f"the columns start high on the page: {top}"

    assert page.locator(".tb-col-me .tb-card", has_text="Archive").count() == 0, "not started: not in Me"
    toggle = page.locator(".tb-later-toggle")
    assert "Noch nicht angefangen" in toggle.inner_text() and toggle.get_attribute("aria-expanded") == "false"
    assert page.locator(".tb-later .tb-card").count() == 0
    toggle.click()
    page.wait_for_selector(".tb-later .tb-card")
    assert page.locator(".tb-later .tb-card", has_text="Archive").count() == 1

    pricing = page.locator(".tb-col-me .tb-card", has_text="Pricing call")
    assert pricing.count() == 1 and "mit Kim" in pricing.inner_text()
    ctx.close()
    assert not problems, "\n".join(problems)


# ---------------------------------------------------------------- what overlaps or runs out of the page

WIDTHS = [(1180, 800), (620, 900)]
READ_FAILED = "driver example failed (exit 1): example_driver: read-screen failed: Error: no such surface, with a long tail behind it"
# names as long as real ones, over the demo's short ones: [what stands in mock.js, what stands there instead]
LONG_NAMES = [
    ("name: 'alpha-release', workspace: 'Ops', state: 'needs-you', last",
     "name: 'Answers to the open questions of the alpha release', workspace: 'Operations', state: 'needs-you', last"),
    ("labels: ['enhancement'], people: ['demo-user']",
     "labels: ['enhancement'], people: ['a-rather-long-login', 'another-long-login', 'one-more-long-login', 'demo-user']"),
]
FAILED_READ = ("if (url.pathname === '/api/tab/screen') {",
               "if (url.pathname === '/api/tab/screen') { return fail(502, 'unreadable', '" + READ_FAILED + "')")
UNSTARTED = ("if (tab.unstarted) return ok(", "if (tab.ref === 'surface:7') return ok(")


def _filled(browser, base_url, size, swaps, query=""):
    """The demo at `size` with the texts of its mock.js swapped, on its first page."""
    mock = (DOCS / "cockpit-demo" / "mock.js").read_text(encoding="utf-8")
    for old, new in swaps:
        assert mock.count(old) == 1, old
        mock = mock.replace(old, new)
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]})
    page = ctx.new_page()
    page.route("**/mock.js", lambda r: r.fulfill(body=mock, content_type="text/javascript"))
    page.goto(f"{base_url}?lang=de{query}")
    page.wait_for_selector(".pagebar-tabs [role=tab]")
    _steady(page)
    page.set_default_timeout(10_000)
    return ctx, page


# the parts of a row that are drawn, each with its box, and what of them stands over another or out of the row
_ROW = """sel => { const row = document.querySelector(sel), b = row.getBoundingClientRect(), out = []
  const parts = [...row.children].filter(e => e.getBoundingClientRect().width > 0)
  const text = e => { const r = document.createRange(); r.selectNodeContents(e); return [...r.getClientRects()] }
  const boxes = parts.map(e => ({ name: e.className || e.tagName, clip: getComputedStyle(e).overflowX !== 'visible',
    own: e.getBoundingClientRect(), all: [e.getBoundingClientRect(), ...text(e)] }))
  for (const p of boxes) for (const r of (p.clip ? [p.own] : p.all)) {
    if (r.right > b.right + 1) out.push(`${p.name} runs out by ${Math.round(r.right - b.right)}`)
    for (const q of boxes) if (q !== p && r.left < q.own.right - 1 && r.right > q.own.left + 1 && r.top < q.own.bottom - 1 && r.bottom > q.own.top + 1)
      out.push(`${p.name} over ${q.name}`)
  }
  return [...new Set(out)] }"""


@pytest.mark.parametrize("size", WIDTHS, ids=lambda s: str(s[0]))
@pytest.mark.parametrize("read", [None, FAILED_READ, UNSTARTED], ids=["read", "failed", "unstarted"])
def test_the_head_of_a_tab_and_the_bar_above_it_keep_their_parts_apart(base_url, browser, size, read):
    ctx, page = _filled(browser, base_url, size, [LONG_NAMES[0], *([read] if read else [])], "&chat=workspaces")
    page.locator(".pagebar-tabs > [role=tab]", has_text="Chat").click()
    page.locator(".room-item", has_text="Answers to the open").first.click()
    page.wait_for_selector(".tabview-head .tabview-title:has-text('Answers')")
    page.wait_for_timeout(400)
    assert page.evaluate(_ROW, ".tabview-head") == []
    assert page.evaluate(_ROW, ".field-bar") == []
    assert page.locator(".tabview-title").bounding_box()["width"] > 100
    ctx.close()


@pytest.mark.parametrize("size", WIDTHS, ids=lambda s: str(s[0]))
def test_a_row_with_many_people_stays_on_the_tracker_page(base_url, browser, size):
    ctx, page = _filled(browser, base_url, size, [LONG_NAMES[1]])
    page.locator(".pagebar-tabs > [role=tab]", has_text="Tracker").click()
    page.wait_for_selector(".ghl-row")
    page.wait_for_timeout(250)
    over = page.evaluate("() => [...document.querySelectorAll('.ghl *')].map(e => Math.round(e.getBoundingClientRect().right - innerWidth))")
    assert max(over) <= 0
    assert page.evaluate("() => document.documentElement.scrollWidth - innerWidth") <= 0
    ctx.close()


def test_the_steps_of_a_tile_stay_inside_it(base_url, browser):
    # the narrowest tile the grid allows, with the buttons a tile may carry
    ctx, page = _filled(browser, base_url, WIDTHS[0], [])
    over = page.evaluate("""() => { const box = document.createElement('div')
      box.className = 'rview'; box.style.width = '230px'
      box.innerHTML = `<div class="rtiles"><article class="rtile rt-ok"><header class="rtile-head"><h4 class="rtile-title">A title</h4></header>
        <footer class="rtile-foot">${['Dienste (12)', 'Im Browser öffnen', 'Claude fragen', 'Zurückstellen'].map(w =>
          `<button type="button" class="btn btn-ghost btn-xs"><span class="btn-label">${w}</span></button>`).join('')}</footer></article></div>`
      document.getElementById('main').append(box)
      const right = box.querySelector('.rtile').getBoundingClientRect().right
      return [...box.querySelectorAll('.rtile *')].map(e => Math.round(e.getBoundingClientRect().right - right)) }""")
    assert max(over) <= 0
    ctx.close()
