"""Opens the public page in a real browser, as a guest and as the owner, against the real backend script and a pretend Sheet.
    pip install playwright && playwright install chromium && npm install --no-save axe-core@4.14.1 && python tests/check_page.py"""
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).parent
SITE = "http://127.0.0.1:8770/"
AXE = HERE.parent / "node_modules" / "axe-core" / "axe.min.js"
server = subprocess.Popen(["node", str(HERE / "page_server.js")], stdout=subprocess.PIPE)
assert server.stdout.readline().strip() == b"up"
down = {"on": False}
bad = []


def backend(route):
    if down["on"]:
        return route.abort()
    body = urllib.request.urlopen(urllib.request.Request(SITE, data=(route.request.post_data or "").encode())).read()
    route.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*", "Content-Type": "application/json"}, body=body)


def names(page):
    return [t.split("\n")[0] for t in page.locator("#list summary .name").all_inner_texts()]


def reach(page):  # WCAG 2.2 AA, checked by axe
    if not AXE.exists():
        assert "--axe" not in sys.argv, "axe-core is not installed"
        return
    page.evaluate(AXE.read_text(encoding="utf-8"))
    found = page.evaluate("axe.run({runOnly:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}).then(r=>r.violations.map(v=>v.id+': '+v.nodes.slice(0,3).map(n=>n.target+' '+n.failureSummary).join(' | ')))")
    assert not found, "\n".join(found)


def fast_and_live(new):
    p = new()
    assert len(names(p)) == 5 and not p.is_visible("#stale")
    expect(p.locator("#ask")).to_be_visible()  # the live answer brings the chat
    reach(p)


def filters(new):
    p = new()
    p.click('#sectors button:has-text("Fintech")')
    assert names(p) == ["Metafin", "WealthQ"] and "sector=Fintech" in p.url
    p.click("#moretoggle"); p.select_option("#stage", "Series B or later"); p.check("#rep")
    assert names(p) == ["Metafin"]
    reach(p)
    p.reload(); expect(p.locator("#shown")).to_have_text("Showing 1 of 5")
    p.click("#clear"); assert len(names(p)) == 5
    assert not p.is_visible("#statusbox"), "status is for the owner"
    assert names(new("?sector=Fintech&stage=%3Cimg%20src%3Dx%3E")) == ["Metafin", "WealthQ"], "an odd link is harmless"


def reports(new):
    p = new("?report=Metafin", wait="#rtitle")
    expect(p.locator("#rtitle")).to_have_text("Metafin")
    reach(p)
    p.click("text=Back to the list"); assert "report=" not in p.url and p.is_visible("#list")
    p.locator("#list summary").first.click(); p.click("text=Read the full report"); expect(p.locator("#rtitle")).to_be_visible(); assert p.url.endswith("?report=Metafin")
    p.go_back(); expect(p.locator("#list")).to_be_visible()
    q = new("?report=Nobody", wait="#shown:not(:empty)"); expect(q.locator("#state")).to_be_visible(); assert len(names(q)) == 5


def when_google_is_down(new):
    down["on"] = True
    try:
        p = new()
        expect(p.locator("#stale")).to_contain_text("Showing the list saved on 23 December")
        assert len(names(p)) == 5 and not p.is_visible("#ask")
        p.locator("#list summary").first.click(); p.click("text=Read the full report"); expect(p.locator("#rtitle")).to_have_text("Metafin")
        p.click("text=Back to the list"); down["on"] = False; p.click("#stale button"); expect(p.locator("#stale")).to_be_hidden(); expect(p.locator("#ask")).to_be_visible()
        p.errs.clear()  # the browser reports the calls that were cut on purpose
    finally:
        down["on"] = False


def owner(new):
    p = new()
    p.click("#who button"); p.fill("#pass", "wrong passcode"); p.click("#enter button"); expect(p.locator("#wrong")).to_contain_text("isn't right")
    p.fill("#pass", "correct horse battery"); p.click("#enter button"); expect(p.locator("#who button")).to_have_text("Sign out")
    p.click(".tabs [data-go=keys]"); assert "gsk_" not in p.content(); reach(p)
    p.click(".tabs [data-go=startups]"); p.locator("#list summary").first.click()
    assert p.locator("#list details[open] .acts button").all_inner_texts()[-3:] == ["Pass", "Mark contacted", "Back to new"]
    p.click("#who button"); expect(p.locator("#who button")).to_have_text("Owner sign-in"); assert "Loan losses" not in p.content(), "nothing private stays after signing out"


def small_and_dark(new):
    p = new("?sector=Fintech&stage=Series+B+or+later", viewport={"width": 360, "height": 740}, color_scheme="dark")
    assert p.evaluate("document.documentElement.scrollWidth") <= 360, "no sideways scrolling"
    reach(p)


def other_pages(new):
    for f in ("about.html", "404.html"):
        p = new(f, wait="h1"); reach(p); p.errs.clear() if f == "404.html" else None  # its style address is fixed to the live site


with sync_playwright() as play:
    browser = play.chromium.launch()
    for check in (fast_and_live, filters, reports, when_google_is_down, owner, small_and_dark, other_pages):
        pages = []

        def new(path="", wait="#head:not(:empty)", **how):
            c = browser.new_context(**how); c.set_default_timeout(15000); c.route("https://script.google.com/**", backend); p = c.new_page(); p.errs = []
            p.on("pageerror", lambda e: p.errs.append(str(e))); p.on("console", lambda m: p.errs.append(m.text) if m.type == "error" else None)
            p.goto(SITE + path); p.wait_for_selector(wait); pages.append(p); return p
        try:
            check(new); errs = [e for p in pages for e in p.errs]; assert not errs, json.dumps(errs)
            print("PASS ", check.__name__)
        except Exception as e:  # noqa: BLE001
            bad.append(check.__name__); print("FAIL ", check.__name__, "\n     ", str(e)[:1500])
            if pages: pages[-1].screenshot(path="page-failure.png")
    browser.close()
server.kill()
sys.exit(1 if bad else 0)
