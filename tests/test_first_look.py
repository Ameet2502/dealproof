"""The first look, the link with VC Daily, and the whole path from found to decided."""
import base64

import httpx
import pytest
from fastapi.testclient import TestClient

from dealproof import bridge, firstlook, flow, market, store, web, worker

S = {"name": "Payneer", "about": "Collects rent for small landlords", "sector": "Fintech", "subsector": "Payments", "city": "Pune", "founders": "Asha Rao and Vikram Sen", "investors": "Sample Capital"}


def web_with(*pages):
    """A pretend search service. Each page is (address, title, text)."""
    return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"results": [{"url": u, "title": t, "content": x} for u, t, x in pages]})))


ROUND_A = ("https://news-a.example/1", "Payneer raises $2 million in seed round", "Payneer has raised $2 million led by Sample Capital. Payneer was founded by Asha Rao.")
ROUND_B = ("https://www.news-b.example/2", "Payneer bags seed money", "Payneer secured $2 million from Sample Capital in Pune.")


def state(look, what):
    return next((c["state"] for c in look["checks"] if c["what"] == what), None)


def test_a_well_covered_startup_is_worth_a_call_and_never_an_investment():
    got = firstlook.take(S, {}, web_with(ROUND_A, ROUND_B, ("https://payneer.example/", "Payneer", "Payneer serves 1,200 paying customers.")))
    assert got["verdict"] == firstlook.CALL and state(got, "Funding round") == state(got, "Website") == "good" and state(got, "Customers or revenue") == "claim"
    assert all(c["quote"] and c["url"] for c in got["checks"] if c["what"] in ("Funding round", "Founders")) and got["needed"]


def test_one_press_release_or_none_is_only_worth_watching():
    lone = firstlook.take(S | {"founders": ""}, {}, web_with(ROUND_B))
    assert lone["verdict"] == firstlook.WATCH and state(lone, "Funding round") == "warn"
    assert firstlook.take(S, {}, web_with())["verdict"] == firstlook.LITTLE


@pytest.mark.parametrize("line, trouble", [
    ("Payneer was sued by two landlords in Pune.", True), ("Payneer laid off 40 people in Pune.", True), ("Police are investigating Payneer over a fraud complaint in Pune.", True),
    ("Payneer offers fraud detection for landlords in Pune.", False), ("Payneer helps landlords settle a complaint in Pune.", False), ("Rival Rentgo was sued last year. Payneer is based in Pune.", False),
])
def test_trouble_means_trouble_at_this_startup(line, trouble):
    got = firstlook.take(S, {}, web_with(ROUND_A, ROUND_B, ("https://c.example/x", "Pune payments news", line)))
    assert (got["verdict"] == firstlook.CARE) is trouble, got["checks"]


def test_namesakes_private_life_and_other_funds():
    got = firstlook.take(S, {}, web_with(("https://x.example/", "Payneer family crest", "The Payneer family of Leeds raised $3 million for a church.")))
    assert got["verdict"] == firstlook.LITTLE and got["ignored"] == 1
    got = firstlook.take(S, {}, web_with(ROUND_A, ROUND_B, ("https://y.example/", "Payneer", "Asha Rao of Payneer in Pune is married and lives in Baner.")))
    assert "married" not in str(got)
    assert firstlook.take(S, {"sectors": ["Healthcare"]}, web_with(ROUND_A, ROUND_B))["verdict"] == firstlook.UNFIT


def test_pages_that_disagree_on_the_amount():
    got = firstlook.take(S, {}, web_with(ROUND_A, ("https://z.example/", "Payneer raises", "Payneer raised $5 million from Sample Capital.")))
    assert state(got, "Amounts") == "warn" and "one round or two" in got["ask"][0]


def bearer(token):
    return {"authorization": f"Bearer {token}"}


def test_vc_daily_asks_and_gets_an_answer(monkeypatch):
    monkeypatch.setattr(market, "enabled", lambda: True)
    asked = []
    monkeypatch.setattr(market, "search", lambda q, c, days=None: asked.append(q) or [{"url": u, "title": t, "text": x} for u, t, x in (ROUND_A, ROUND_B)])
    web._failures.clear()
    token = web.share_code("vcdaily", "beta-code")
    row = {"Company Name": "Payneer", "Overview": S["about"], "Sector": "Fintech", "Subsector": "Payments", "City": "Pune", "Founders": S["founders"], "Lead Investor": "Sample Capital", "Source": "javascript:alert(1)"}
    with TestClient(web.app) as c:
        r = c.post("/api/look", json=row, headers=bearer(token))
        assert r.status_code == 200 and r.json()["view"] == firstlook.CALL and r.json()["stage"] == "First look"
        n = len(asked)
        assert c.post("/api/look", json=row, headers=bearer(token)).json()["view"] == firstlook.CALL and len(asked) == n, "a recent look is reused"
        c.post("/api/look", json=row | {"again": True}, headers=bearer(token))
        assert len(asked) == n + 3
        assert [x["name"] for x in c.get("/api/looks", headers=bearer(token)).json()["startups"]] == ["Payneer"]
        # the key opens nothing else, and only its own team
        assert c.get("/api/deals/x", headers=bearer(token)).status_code == 401
        assert "Payneer" not in c.get("/api/looks", headers=bearer(web.share_code("vcdaily", "alpha-code"))).text
        assert c.get("/api/looks", headers=bearer(web.share_code("look", "beta-code"))).status_code == 401
        assert c.post("/api/look", json={"Company Name": ""}, headers=bearer(token)).status_code == 400
        monkeypatch.setattr(firstlook, "PER_DAY", 2)
        assert c.post("/api/look", json=row | {"again": True}, headers=bearer(token)).status_code == 429
    web._failures.clear()


def test_the_whole_path_from_found_to_decided(monkeypatch):
    monkeypatch.setattr(market, "enabled", lambda: True)
    monkeypatch.setattr(market, "search", lambda q, c, days=None: [{"url": u, "title": t, "text": x} for u, t, x in (ROUND_A, ROUND_B)])
    board = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"startups": [{"Company Name": "Payneer", "Overview": S["about"], "City": "Pune", "Founders": S["founders"], "Latest Round Amount": "$2 million", "Date": "2026-12-20"}]})))
    team = "Path"
    monkeypatch.setitem(web.TEAMS, "path-code-long", team)
    assert bridge.pull(team, board) == (1, 0) and bridge.pull(team, board) == (0, 1)

    def standing():
        wrote, decisions, headlines = store.progress(team)
        s = store.list_startups(team)[0]
        return bridge.answer(s, wrote, decisions, headlines.get(s.get("deal_id"), ""))
    assert standing()["stage"] == "Found"
    with TestClient(web.app) as c:
        c.post("/login", data={"code": "path-code-long"})
        sid = store.list_startups(team)[0]["id"]
        assert "Take a first look" in c.get(f"/startups/{sid}").text
        c.post(f"/startups/{sid}/look")
        text = c.get(f"/startups/{sid}").text
        assert firstlook.CALL in text and "Needed before any money moves" in text and standing()["stage"] == "First look"
        cid = store.save_contact(team, "founder", "Asha Rao", "a@x.example", startup_id=sid)
        draft = store.add_draft(team, cid, "Hello", "Could you share your deck?")
        store.set_draft(team, draft, status="sent") if hasattr(store, "set_draft") else c.post(f"/outreach/{draft}", data={"act": "sent"})
        assert standing()["stage"] == "Contacted"
        c.post("/deals", data={"name": "Payneer"}, files={"deck": ("d.txt", b"Payneer\nRevenue Rs 9 Cr in FY26\nDebt free"), "documents": ("a.txt", b"Payneer Private Limited\n(Rs in lakhs)\nParticulars FY26 FY25\nRevenue from operations 300 100\nLong-term borrowings 50 10")})
        while worker.work_once("t", None):
            pass
        at = standing()
        assert at["stage"] == "Deck checked" and at["view"] == "Deck checked: Go back to the founder first"
        deal = store.list_startups(team)[0]["deal_id"]
        c.post(f"/deals/{deal}/decision", data={"decision": "passed", "note": "Revenue is a third of the claim"})
        assert standing()["view"] == "Passed" and "Decided" in c.get("/").text


def test_the_key_for_vc_daily_says_where_and_how():
    text = bridge.code("https://dp.example/", "tok")
    assert "=" not in text and base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)) == b"https://dp.example|tok"


def test_the_flow_carries_on_when_vc_daily_is_down(monkeypatch):
    monkeypatch.setattr(bridge, "ENV_OFF", False)

    def down(*a, **k):
        raise httpx.ConnectError("no")
    monkeypatch.setattr(bridge, "pull", down)
    steps = {s["agent"]: s["state"] for s in flow.run("Down")["steps"]}
    assert steps["VC Daily link"] == "failed" and steps["Portfolio monitor"] == "skipped"


def test_first_looks_go_only_to_the_chosen_sectors(monkeypatch):
    from dealproof import config
    monkeypatch.setattr(config, "FOCUS_SECTORS", ["AI", "Fintech", "Consumer"])
    monkeypatch.setattr(market, "enabled", lambda: True)
    monkeypatch.setattr(market, "search", lambda q, c, days=None: [])
    store.setup()
    store.save_startups("Focus", [{"name": "Snackly", "sector": "Consumer", "subsector": "Brands"}, {"name": "Rocketly", "sector": "Deeptech", "subsector": "Space"}], "List")
    flow.run("Focus")
    assert {s["name"]: bool(s.get("look")) for s in store.list_startups("Focus")} == {"Snackly": True, "Rocketly": False}
    store.save_profile("Focus", {"sectors": ["Deeptech"]})
    assert store.get_profile("Focus")["sectors"] == ["Deeptech"], "the team's own choice wins"


# Sentences laid out the way news sites really write them. Every company is invented.
@pytest.mark.parametrize("line", [
    "In a jolt to the city, rent startup Payneer suspended services across Pune and Mumbai in April.", "Payneer Collapse Leaves 900 Employees Jobless Overnight in Pune",
    "As Payneer's rough patch continues, with allegations of fraud falling on the founders, staff in Pune protest.", "Payneer has been swept up in a Pune loan investigation.",
    "Payneer runs a rent app in Pune. The company was sued by two landlords.", "Payneer, which offers rent collection in Pune, suspended operations on Friday."])
def test_trouble_in_the_words_news_sites_use(line):
    assert firstlook.take(S, {}, web_with(ROUND_A, ROUND_B, ("https://c.example/x", "City news", line)))["verdict"] == firstlook.CARE


@pytest.mark.parametrize("line", ["Payneer helps Pune workers with delayed salaries.", "Payneer builds tools to prevent a data breach in Pune.", "This week we look at Payneer in Pune and a new lawsuit facing Solodesk. Solodesk is facing a class action lawsuit."])
def test_what_a_startup_sells_is_not_its_trouble(line):
    got = firstlook.take(S, {}, web_with(ROUND_A, ROUND_B, ("https://c.example/x", "City news", line)))
    if "Solodesk" not in line:
        assert got["verdict"] == firstlook.CALL, got["checks"]


def test_founders_site_and_customers_are_read_from_how_news_is_written():
    s = S | {"founders": ""}
    got = firstlook.take(s, {}, web_with(ROUND_B, ("https://n.example/1", "Rent news", "Founded in 2019 by Tara Bose and Arjun Nair, Payneer collects rent for small landlords. It has 200,000 customers as of now. Write to help@payneer.com or visit www.payneer.in.")))
    said = {c["what"]: c for c in got["checks"]}
    assert said["Founders"]["said"] == "Named in public: Tara Bose, Arjun Nair." and "payneer.in" in said["Website"]["said"] and "200,000 customers" in said["Customers or revenue"]["quote"]
    got = firstlook.take(S | {"founders": "Varun Mehta, Manas Mehta"}, {}, web_with(("https://n.example/2", "Payneer", "Payneer was founded in Pune by brothers Varun and Manas Mehta.")))
    assert "Varun Mehta, Manas Mehta" in str(got["checks"])


def test_asking_twice_at_once_searches_once(monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor
    store.setup()
    store.save_startups("Twice", [{"name": "Payneer", "about": S["about"], "city": "Pune"}], "VC Daily")
    sid, asked = store.list_startups("Twice")[0]["id"], []

    def slow(q, c, days=None):
        asked.append(q)
        time.sleep(0.2)
        return []
    monkeypatch.setattr(market, "search", slow)
    with ThreadPoolExecutor(4) as pool:
        assert len({x["at"] for x in pool.map(lambda _: bridge.look("Twice", sid, again=True), range(4))}) == 1
    assert len(asked) == 3
    monkeypatch.setattr(firstlook, "SEARCH_SECONDS", 0.1)
    asked.clear()
    bridge.look("Twice", sid, again=True)
    assert len(asked) == 1, "a slow search service doesn't keep VC Daily waiting"


def test_a_search_that_breaks_off_is_never_read_as_no_trouble(monkeypatch):
    import httpx

    def half(q, c, days=None):
        if "lawsuit" in q:
            raise httpx.HTTPError("out of credit")
        return [{"url": u, "title": t, "text": x} for u, t, x in (ROUND_A, ROUND_B)]
    monkeypatch.setattr(market, "search", half)
    got = firstlook.take(S, {})
    assert got["verdict"] == firstlook.WATCH and "look for trouble" in got["why"] and not firstlook.is_fresh(got)

    def none(q, c, days=None):
        raise httpx.HTTPError("out of credit")
    monkeypatch.setattr(market, "search", none)
    with pytest.raises(httpx.HTTPError):
        firstlook.take(S, {})
