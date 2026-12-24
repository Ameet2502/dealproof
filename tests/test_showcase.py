"""The open pages: no code to type, and nothing private on them."""
import httpx
import pytest
from fastapi.testclient import TestClient

from dealproof import bridge, config, showcase, store, web

ROW = {"Company Name": "Opendemo", "Overview": "Collects rent for small landlords", "Sector": "Fintech", "Subsector": "Payments", "City": "Pune", "Founders": "Asha Rao", "Company Stage": "Seed",
       "Latest Round Amount": "$2 million", "Investors": "Sample Capital", "Date": "2026-12-20", "Source": "https://news-a.example/1"}
LOOK = {"verdict": "Look closer first", "why": "SECRET-why", "at": "2026-12-24T10:00", "pages": 4, "ask": ["SECRET-ask"], "needed": ["SECRET-needed"], "checks": [
    {"what": "Funding round", "state": "good", "said": "Two pages agree.", "quote": "Opendemo raised $2 million", "url": "https://news-a.example/1", "site": "news-a.example"},
    {"what": "Trouble", "state": "warn", "said": "SECRET-warn", "quote": "SECRET-quote", "url": "https://news-b.example/1", "site": "news-b.example"}]}


def board(*rows):
    return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"startups": list(rows)})))


@pytest.fixture
def visitor(monkeypatch, request):
    name = "Open " + request.node.name[:60]
    monkeypatch.setitem(web.TEAMS, "open-code-" + name, name)
    monkeypatch.setattr(config, "PUBLIC", True)
    monkeypatch.setattr(showcase, "team", lambda: name)
    monkeypatch.setattr(showcase, "KEEP", 0)
    showcase._kept.clear()
    c = TestClient(web.app)
    c.name = name
    return c


def test_no_code_needed_and_only_public_facts_show(visitor):
    team = visitor.name
    assert "being brought in" in visitor.get("/").text
    bridge.pull(team, board(ROW))
    store.save_startups(team, [{"name": "Opendemo", "look": LOOK}], bridge.SOURCE)
    store.save_startups(team, [{"name": "Opendemo", "about": "SECRET-tracxn", "revenue": 98765432, "founders": "SECRET-founder"}, {"name": "Closeddemo", "about": "SECRET-list", "sector": "Fintech"}], "Tracxn")
    row = next(s for s in store.list_startups(team) if s["name"] == "Opendemo")
    other = next(s for s in store.list_startups(team) if s["name"] == "Closeddemo")
    store.review_startup(team, row["id"], "passed", "SECRET-reason")
    home, one = visitor.get("/"), visitor.get(f"/startups/{row['id']}")
    assert home.status_code == one.status_code == 200 and "Opendemo" in home.text and "Collects rent" in one.text and "Two pages agree" in one.text and "Asha Rao" in one.text
    for text in (home.text, one.text):
        assert "SECRET" not in text and "Closeddemo" not in text and "98765432" not in text and "9.88" not in text and "assed" not in text and "Look closer" not in text
        assert 'method="post"' not in text
    assert "shown to the team only" in one.text and "of 100" not in home.text + one.text, "no score without accounts"
    assert visitor.get(f"/startups/{other['id']}").status_code == 404, "an imported startup can't be opened by its address"
    assert "Opendemo" not in visitor.get("/?sector=AI").text and "Opendemo" in visitor.get("/?sector=Fintech").text


def test_everything_else_still_needs_the_team(visitor):
    bridge.pull(visitor.name, board(ROW))
    sid = store.list_startups(visitor.name)[0]["id"]
    for path in ("/queue", "/queue.csv", "/deals", "/deals/x", "/ask?q=fintech", "/outreach", "/scout", "/portfolio", "/lps", "/fund", "/agents", "/activity", "/backup.zip"):
        r = visitor.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login", path
    for path in (f"/startups/{sid}/look", f"/startups/{sid}/review", f"/startups/{sid}/remove", "/deals", "/import", "/flow", "/demo", "/vcdaily", "/ask/web", "/fund", "/outreach/draft"):
        r = visitor.post(path, data={"q": "x", "status": "passed"}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login", path
    assert visitor.get("/api/looks").status_code == visitor.post("/api/look", json={"name": "x"}).status_code == 401
    assert store.get_startup(visitor.name, sid)["status"] == "new"


def test_the_team_gets_in_without_typing_and_sees_its_own_pages(visitor):
    code = "open-code-" + visitor.name
    link = "/open/" + web.share_code("work", code)
    assert visitor.get(link).status_code == 200
    assert "What are you looking for?" in visitor.get("/").text and visitor.get("/deals").status_code == 200
    assert visitor.get("/login", follow_redirects=False).headers["location"] == "/", "a signed in person never sees the code box"
    assert visitor.post("/logout", follow_redirects=False).headers["location"] == "/"
    assert "Startups worth a look" in visitor.get("/").text


def test_taken_off_vc_daily_means_taken_off_here(visitor):
    bridge.pull(visitor.name, board(ROW, ROW | {"Company Name": "Goneworks"}))
    assert "Goneworks" in visitor.get("/").text
    bridge.pull(visitor.name, board(ROW))
    assert "Goneworks" not in visitor.get("/").text and "Opendemo" in visitor.get("/").text


def test_switched_off_the_plain_address_asks_for_the_code(visitor, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC", False)
    assert visitor.get("/", follow_redirects=False).headers["location"] == "/login"


def test_a_visit_brings_in_the_list_once_and_never_waits(visitor, monkeypatch):
    calls = []
    monkeypatch.setattr(bridge, "ENV_OFF", False)
    monkeypatch.setattr(bridge, "pull", lambda team: calls.append(team))
    showcase._pulled.clear()
    for _ in range(5):
        assert visitor.get("/").status_code == 200
    import time
    time.sleep(0.3)
    assert calls == [visitor.name]
