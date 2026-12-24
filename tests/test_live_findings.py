"""What the first live run on real startups showed, kept as tests."""
import httpx
import pytest
from datetime import date, timedelta
from fastapi.testclient import TestClient

from dealproof import bridge, demo, extract, firstlook, lead, market, rank, store, web


def test_the_same_words_with_other_hyphens_and_quote_marks_still_match():
    page = "Bengaluru-based fintech startup **Udhaardemo** raised $2.8 million, the founder's first round"
    said = "Bengaluru\u2011based fintech startup Udhaardemo raised $2.8\u202fmillion, the founder\u2019s first\u200b round"
    assert extract.squash(said) in extract.squash(page)
    assert extract.squash("raised $3.8 million") not in extract.squash(page), "another number is still another number"


class Model:
    name = "m"

    def __init__(self, *found):
        self.found = found

    def json(self, *_):
        return {"startups": list(self.found)}


def test_web_finder_keeps_real_finds_and_drops_invented_ones(monkeypatch):
    pages = [{"title": "Udhaardemo raises seed round", "url": "https://a.example/1", "text": "Funding news. Bengaluru-based Udhaardemo lends to small shops. It raised $2 million."}]
    monkeypatch.setattr(market, "search", lambda q, client=None: pages)
    brief = {"sectors": ["Fintech"], "cities": ["Bengaluru"], "stages": ["seed"], "text": "fintech"}
    found, _ = lead.from_web(brief, Model({"name": "Udhaardemo", "source": 1, "quote": "Udhaardemo is a lender for small shops in Bengaluru"}, {"name": "Inventeddemo", "source": 1, "quote": "Inventeddemo lends to shops"},
                                          {"name": "Udhaardemo", "source": 0, "quote": "Udhaardemo raises seed round"}, {"name": "Udhaardemo", "source": 9, "quote": "x"}), client=object())
    assert [f["name"] for f in found] == ["Udhaardemo"], "one real, no invented name, no bad source number"
    assert found[0]["about"] == "Bengaluru-based Udhaardemo lends to small shops.", "the page's own line replaces the model's rewording"


def test_two_known_facts_do_not_make_a_score():
    new = [{"name": f"S{i}", "sector": "Fintech", "subsector": "Lending", "last_round_date": (date.today() - timedelta(days=i)).isoformat()} for i in range(6)]
    trends = rank.trends(new, [])
    assert trends[("Fintech", "")]["score"] is None, "a list with only this month's rounds can't say a sector is heating up"
    rows = rank.queue(new, {"sectors": ["Fintech"]}, trends)
    assert not rows[0]["rating"]["sure"]
    old = {"name": "Old", "sector": "Fintech", "subsector": "Lending", "last_round_date": (date.today() - timedelta(days=500)).isoformat()}
    assert rank.trends([*new, old], [])[("Fintech", "")]["score"] > 80
    full = {"name": "Full", "sector": "Fintech", "revenue": 5e7, "prev_revenue": 2e7, "profit": -1e6, "cash": 2e7, "burn": 1e6, "debt": 0, "valuation": 5e8, "ask": 5e7}
    assert rank.queue([full], {"sectors": ["Fintech"]}, {})[0]["rating"]["sure"]


def test_no_score_is_shown_when_little_is_known(monkeypatch):
    monkeypatch.setitem(web.TEAMS, "live-findings-code-1", "Live findings")
    store.save_startups("Live findings", [{"name": "Thindemo", "about": "Loans for shops", "sector": "Fintech"}], "VC Daily")
    store.save_profile("Live findings", {"sectors": ["Fintech"]})
    c = TestClient(web.app)
    c.post("/login", data={"code": "live-findings-code-1"})
    one = c.get(f"/startups/{store.list_startups('Live findings')[0]['id']}").text
    assert "No score yet" in one and "of 100, number" not in one and "No score" in c.get("/queue").text
    store.save_startups("Live findings", [{"name": "=Formulademo", "about": "x", "sector": "Fintech"}], "VC Daily")
    sheet = c.get("/queue.csv").text
    assert "'=Formulademo" in sheet and ",'," not in sheet, "a formula is made harmless and an empty cell stays empty"


@pytest.mark.parametrize("line,claim", [("Yeardemo was founded in 2018 by Asha Rao and helps customers install solar pumps.", False), ("Yeardemo has 1,200 customers in Pune since 2018.", True),
    ("Letters: a customer can write to Yeardemo Finance, Level 2, Sample Tower, Gurugram, 122002.", False), ("In 2024 Yeardemo customers asked for more.", False), ("Yeardemo reported revenue of Rs 12 crore in FY2025.", True), ("Yeardemo serves over 40,000 farmers.", True)])
def test_a_year_is_not_a_customer_figure(monkeypatch, line, claim):
    monkeypatch.setattr(market, "search", lambda q, client=None: [{"title": "Yeardemo solar loans", "url": "https://a.example/1", "text": line}])
    got = firstlook.take({"name": "Yeardemo", "about": "Loans for solar pumps", "founders": "Asha Rao"}, {}, client=object())
    assert (next(c for c in got["checks"] if c["what"] == "Customers or revenue")["state"] == "claim") is claim


def test_investors_are_listed_once():
    assert bridge.tidy({"name": "X", "about": "AI", "investors": "Radical Demo, Khosla Demo, Alphabet Demo", "lead": "Radical Demo and Khosla Demo"})["investors"] == "Radical Demo, Khosla Demo, Alphabet Demo"


def test_removing_the_demo_leaves_nothing_behind():
    team = "Demo leaver"
    store.save_profile(team, {"sectors": ["AI"]})
    demo.load(team)
    assert store.get_profile(team)["fund"] == "Demo Seed Fund" and store.get_profile(team)["sectors"] == ["AI"]
    demo.remove(team)
    left = store.get_profile(team)
    assert left == {"sectors": ["AI"]} and not store.list_startups(team) and not store.list_deals(team)[1], "the starter list of public LPs is real, so it stays"


@pytest.mark.parametrize("title,name", [
    ("Bengaluru Fintech Spinnedemo Raises $2.8M Seed to Push Credit on UPI - Example Front", "Spinnedemo"),
    ("Oolodemo, a Bengaluru-based fintech startup, raises $7M in seed funding. | Someone posted on the topic | LinkedIn", "Oolodemo"),
    ("Bengaluru Fintech Curio Demo Secures $1.2M in Seed Funding Led by Sample Quotient | Example Story", "Curio Demo"),
    ("Startups Example | Bengaluru-based fintech startup Prosdemo.io raises $4 million in seed funding | Facebook", "Prosdemo.io"),
    ('Example Founders on Facebook: "Bengaluru-based fintech startup Spinnedemo has raised $2.8 million in a Seed round led by Sample Ventures"', "Spinnedemo"),
    ("Mumbai AI startup raises $3 million seed", ""), ("Best Fintech Startups in Bangalore (2026) | Example", ""), ("Indian startups raise $300 million this week", ""), ("India Sample Ventures raises $50 million fund", "")])
def test_startup_named_in_a_headline(title, name):
    assert lead.from_headline(title) == name


def test_web_finder_reads_headlines_the_model_skipped(monkeypatch):
    pages = [{"title": "Pune fintech Skipdemo raises $2 million seed", "url": "https://a.example/1", "text": "# Skipdemo plans to hire."}]
    monkeypatch.setattr(market, "search", lambda q, client=None: pages)
    found, _ = lead.from_web({"sectors": ["Fintech / Lending"], "cities": [], "stages": [], "text": "x"}, Model(), client=object())
    assert [(f["name"], f["sector"], f["subsector"], f["about"]) for f in found] == [("Skipdemo", "Fintech", "Lending", "Skipdemo plans to hire.")]
