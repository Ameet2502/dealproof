"""Daily email, search fallback and the Tracxn connector, all against stand-ins."""
import json
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from dealproof import digest, market, outreach, sourcing, store, tracxn

NOW = datetime(2026, 12, 23, 3, 0)
STORIES = [
    ("Lending startup Kisht Demo raises Rs 12 crore in seed round led by Sample Capital", "Kisht Demo offers credit for school fees to parents. The company was founded in 2023 by Asha Rao and Vikram Sen. It works with 40 schools."),
    ("Payments firm Tapdemo bags $2 million in Series A", "Tapdemo provides soundbox payments for street vendors."),
    ("Snack brand Mittidemo raises $1 million in seed funding", "Mittidemo makes millet snacks sold on D2C channels."),
    ("SEBI eases rules for angel funds", "The regulator changed the minimum."),
    ("Indian startups raised about $219 Mn this week", "A quiet week."),
    ("Sample Partners announces first close of Rs 300 crore fund", "It backs seed companies."),
]


def feed():
    when = (NOW - timedelta(hours=5)).strftime("%a, %d %b %Y %H:%M:%S +0000")
    return "<rss><channel>" + "".join(f"<item><title>{t}</title><link>https://news.example/{i}</link><description>{d}</description><pubDate>{when}</pubDate></item>" for i, (t, d) in enumerate(STORIES)) + "</channel></rss>"


def web(request):
    host = request.url.host
    if "tavily" in host:
        q = json.loads(request.content)["query"]
        rows = []
        if "revenue loss" in q and "Kisht Demo" in q:
            rows = [("Kisht Demo revenue", "https://filings.example/k", "Kisht Demo reported revenue of Rs 3.2 crore in FY26. Other Co made revenue of Rs 900 crore in FY26.")]
        elif "pitch deck" in q and "Tapdemo" in q:
            rows = [("Tapdemo pitch deck", "https://tapdemo.example/deck.pdf", "slides"), ("Other Co pitch deck", "https://x.example", "")]
        elif "analyst" in q or "fellowship" in q:
            rows = [("Investment Analyst, Sample Ventures", "https://jobs.example/1", "venture capital, freshers welcome"), ("Senior Associate, Big VC", "https://jobs.example/2", "venture"), ("VC Intern", "https://jobs.example/3", "venture")]
        return httpx.Response(200, json={"results": [{"title": a, "url": b, "content": c} for a, b, c in rows]})
    if "algolia" in host:
        return httpx.Response(200, json={"hits": []})
    return httpx.Response(200, text=feed() if "yourstory" in host else "<rss><channel></channel></rss>")


@pytest.fixture
def mail(monkeypatch):
    for k, v in {"VC_SMTP_HOST": "smtp.example", "VC_MAIL_FROM": "me@fund.example", "VC_DIGEST_TO": "me@fund.example"}.items():
        monkeypatch.setenv(k, v)
    store.setup()


def client(handler=web):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_daily_email_has_founders_round_accounts_deck_news_and_openings(mail):
    out = []
    said = digest.send("Digest A", None, client(), out.append, now=NOW)
    assert said.startswith("Sent: 2 startup(s)")
    text = out[0].get_body(("plain",)).get_content()
    assert "Founders: Asha Rao and Vikram Sen\n" in text and "₹12 crore, seed, led by Sample Capital" in text
    assert "Revenue ₹3.2 crore in FY2026" in text and "900" not in text  # another company's number stays out
    assert "https://tapdemo.example/deck.pdf" in text and "no public deck" in text
    assert "Mittidemo" not in text  # not one of the sectors asked for
    assert "SEBI eases rules" in text and "first close" in text
    assert "Investment Analyst, Sample Ventures" in text and "Senior Associate" not in text and "VC Intern" not in text
    assert "\u2014" not in text
    assert {s["name"] for s in store.list_startups("Digest A")} == {"Kisht Demo", "Tapdemo"}


def test_daily_email_goes_once_a_day_and_never_repeats_a_startup(mail):
    out = []
    digest.send("Digest B", None, client(), out.append, now=NOW)
    assert digest.send("Digest B", None, client(), out.append, now=NOW) == "Already sent today"
    digest.send("Digest B", None, client(), out.append, now=NOW + timedelta(days=1))
    assert len(out) == 2 and "Kisht Demo" not in out[1].get_body(("plain",)).get_content().split("Review next")[0]


def test_failed_send_can_be_tried_again(mail):
    def broken(_):
        raise OSError("mail server down")
    with pytest.raises(OSError):
        digest.send("Digest C", None, client(), broken, now=NOW)
    out = []
    assert digest.send("Digest C", None, client(), out.append, now=NOW).startswith("Sent: 2")


def test_hostile_story_cannot_inject_into_the_email(mail):
    d = {"day": NOW.date(), "sectors": ["AI"], "startups": [{"name": "Evil<script>\r\nBcc: x@y.z", "about": "<img src=x onerror=alert(1)>", "url": "javascript:alert(1)", "site": "x", "sector": "AI", "subsector": ""}], "news": [], "openings": [], "top": [], "notes": []}
    subject, _, page = digest.render(d)
    assert "\n" not in subject and "\r" not in subject and "<script" not in page and "<img" not in page and "javascript:" not in page


def test_ai_cannot_add_a_founder_who_is_not_in_the_story():
    class Liar:
        def json(self, *_):
            return {"startups": [{"n": 1, "name": "Kisht Demo", "does": "School fee credit", "founders": "Invented Person", "amount": "Rs 900 crore"}, {"n": 2, "name": "Not Printed", "does": "x"}, {"n": 99}, "junk"]}
    story = {"title": "Kisht Demo wins an award", "summary": "Kisht Demo works with schools.", "url": "https://a", "source": "a"}
    got = digest.read_stories([story, story | {"title": "Nothing", "summary": ""}], Liar())
    assert [g["name"] for g in got] == ["Kisht Demo"] and got[0]["founders"] == "" and got[0]["amount"] == ""


def test_search_moves_to_the_next_service_when_credit_runs_out(monkeypatch):
    monkeypatch.setattr(market, "_rest", {})
    for _, k in market.ORDER:
        monkeypatch.setenv(k, "k")
    asked = []

    def reply(r):
        asked.append(r.url.host)
        if "tavily" in r.url.host:
            return httpx.Response(432)
        if "exa" in r.url.host:
            return httpx.Response(429)
        if "brave" in r.url.host:
            return httpx.Response(200, json={"web": {"results": [{"title": "T", "url": "https://ok.example", "description": "D"}]}})
        return httpx.Response(200, json={"organic": []})
    c = client(reply)
    assert market.search("x", c, 3)[0]["url"] == "https://ok.example"
    market.search("y", c)
    assert asked == ["api.tavily.com", "api.exa.ai", "api.search.brave.com", "api.search.brave.com"]


# ---------------------------------------------------------------- Tracxn
class FakeTracxn:
    def __init__(self):
        self.good, self.refreshed, self.calls = "first", 0, []

    def __call__(self, r):
        path = r.url.path
        base = "https://platform.tracxn.com"
        if path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-authorization-server"):
            return httpx.Response(403)  # as the real service answers
        if path == "/.well-known/oauth-protected-resource/mcp":
            return httpx.Response(200, json={"authorization_servers": [base + "/mcp"]})
        if path == "/.well-known/oauth-authorization-server/mcp":
            return httpx.Response(200, json={"authorization_endpoint": base + "/authorize", "token_endpoint": base + "/token", "registration_endpoint": base + "/register", "scopes_supported": ["read"]})
        if path == "/register":
            return httpx.Response(201, json={"client_id": "c1"})
        if path == "/token":
            form = parse_qs(r.content.decode())
            if form["grant_type"] == ["refresh_token"]:
                self.refreshed += 1
                self.good = "second"
            else:
                assert form["code"] == ["abc"] and form["code_verifier"]
            return httpx.Response(200, json={"access_token": self.good, "refresh_token": "r", "expires_in": 3600})
        if r.headers.get("authorization") != "Bearer " + self.good:
            return httpx.Response(401)
        body = json.loads(r.content)
        self.calls.append(body)
        if "id" not in body:
            return httpx.Response(202)
        if body["method"] == "tools/list":
            result = {"tools": [{"name": "search_companies", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "maximum": 50}}, "required": ["query"]}}]}
        elif body["method"] == "tools/call":
            result = {"content": [{"type": "text", "text": json.dumps({"data": [{"companyName": "Tx Demo", "overview": "UPI payments for shops", "city": "Pune", "companyStage": "Seed", "annualRevenueUsd": 100000}]})}]}
        else:
            result = {"protocolVersion": "2025-06-18"}
        reply = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result})
        return httpx.Response(200, headers={"content-type": "text/event-stream", "mcp-session-id": "s1"}, text=f"event: message\ndata: {reply}\n\n")


def test_tracxn_signs_in_once_then_keeps_itself_signed_in():
    store.setup()
    fake = FakeTracxn()
    c = client(fake)
    url = tracxn.begin("T1", "https://app.example/back", c)
    q = parse_qs(urlsplit(url).query)
    assert q["code_challenge_method"] == ["S256"] and q["resource"] == [tracxn.URL]
    with pytest.raises(tracxn.NotConnected):
        tracxn.finish("T1", "abc", "wrong-state", c)
    tracxn.finish("T1", "abc", q["state"][0], c)
    assert tracxn.connected("T1") and not tracxn.connected("T2")
    rows, _ = tracxn.find("T1", {"sectors": ["Fintech / Payments"], "stages": ["seed"]}, None, c, usd_inr=90)
    assert rows[0]["name"] == "Tx Demo" and rows[0]["subsector"] == "Payments" and rows[0]["revenue"] == 9e6
    asked = next(x for x in fake.calls if x["method"] == "tools/call")["params"]["arguments"]
    assert asked["limit"] == tracxn.DAILY and "Payments" in asked["query"]
    link = store.get_link("T1", "tracxn")
    store.save_link("T1", "tracxn", link | {"until": 0})
    tracxn.find("T1", {"sectors": ["AI"], "stages": []}, None, c)
    assert fake.refreshed == 1 and store.get_link("T1", "tracxn")["access"] == "second"


def test_tracxn_tokens_are_encrypted_and_never_go_to_another_site():
    store.setup()
    store.save_link("T3", "tracxn", {"access": "very-secret-token"})
    with store.Session(store.engine) as s:
        assert "very-secret" not in s.get(store.Link, ("T3", "tracxn")).data
    for bad in ("https://evil.example/token", "http://platform.tracxn.com/token", "https://tracxn.com.evil.example/x"):
        with pytest.raises(tracxn.NotConnected):
            tracxn._safe(bad)


@pytest.mark.parametrize("title, want", [
    ("Ambak raises $15 million in Series A round led by Z47 and Quona Capital", ("Ambak", "$15M", "Series A", "Z47 and Quona Capital")),
    ("Isomorph raises $3.5 million in seed funding round led by RTP Global", ("Isomorph", "$3.5M", "seed", "RTP Global")),
    ("Basil Raises INR 60 Crore in Series A Round Led by Vertex Ventures", ("Basil", "\u20b960 crore", "Series A", "Vertex Ventures")),
    ("Exclusive: Spacetech startup Astrobase secures $75 Mn led by Peak XV", ("Astrobase", "$75M", "", "Peak XV")),
    ("Curium Raises $9 Mn To Build Enterprise AI Agents", ("Curium", "$9M", "", "")),
    ("Peak XV raises $1.3 billion for new India fund", None),
    ("PhonePe gets SEBI nod for IPO worth Rs 12,000 crore", None),
    ("Zomato closes 5% higher after Rs 200 crore buyback", None),
    ("Here's how Soket AI raised $23 Mn seed", None),
    ("Karnataka startup policy gets Rs 518 crore boost", None),
    ("Indian Startups Raised About $410 Mn This Week", None),
])
def test_reads_real_headline_styles(title, want):
    s = digest.startup_from({"title": title, "summary": "", "url": "u", "source": "s"})
    assert (s and (s["name"], s["amount"], s["stage"], s["lead"])) == want


def test_uses_the_full_article_in_a_feed():
    from dealproof import scout
    rss = b"""<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item><title>Metademo Nets Rs 150 Cr From Sample Partners To Expand Rural Solar Financing</title><link>https://a.example/m</link>
    <description>Short text...</description><content:encoded><![CDATA[<p>Founded in 2022 by Asha Rao, Vikram Sen and Meera Das, Metademo offers loans to install rooftop solar. The company's operating revenue rose to INR 42 Cr in FY26. It aims to reach revenue of INR 900 Cr by FY30.</p>]]></content:encoded>
    <pubDate>Tue, 22 Dec 2026 11:27:01 +0000</pubDate></item></channel></rss>"""
    s = digest.startup_from(scout.read_feed(rss, "a.example")[0])
    assert (s["name"], s["amount"], s["founders"]) == ("Metademo", "\u20b9150 crore", "Asha Rao, Vikram Sen and Meera Das")
    assert s["accounts"]["text"] == "Revenue \u20b942 crore in FY2026"


@pytest.mark.parametrize("title, body, want", [
    ("L Catterton leads Rs 330 Cr Series C round in supply chain startup Prozo", "", ("Prozo", "L Catterton", "Logistics")),
    ("upGrad invests Rs 38 Cr in AI healthcare startup Lymph Labs", "", ("Lymph Labs", "upGrad", "Health software")),
    ("Blume Ventures leads $4 million seed round of Demoly", "", ("Demoly", "Blume Ventures", "")),
    ("Healthcare startup Zoomedo raises pre-seed round led by Utkarsh Classes founders", "The education group backed it. Education is its main business.", ("Zoomedo", "Utkarsh Classes", "Health software")),
    ("Solar-financing platform Payneer raises Rs 150 Cr led by Lanternrock", "Payneer provides financing solutions for rooftop solar panels and electric vehicles. It may add insurance.", ("Payneer", "Lanternrock", "Lending")),
    ("Deeptech\u2019s Gravity Check, Traya Nets \u20b9500 Cr & More", "", None),
    ("Karnataka invests Rs 500 crore in roads", "", None),
    ("Government invests Rs 90 Cr in chip startup Demochip", "", ("Demochip", "Government", "Semiconductors")),
    ("Truecaller to acquire AI voice assistant startup TaskGenie, creator of hiRobin", "", None),
    ("Battery Smart files DRHP to raise Rs 1,650 Cr through IPO", "", None),
])
def test_real_headline_styles(title, body, want):
    s = digest.startup_from({"title": title, "summary": "", "body": body, "url": "https://a.example", "source": "a"})
    assert (s and (s["name"], s["lead"], s["subsector"])) == want


def test_the_sheet_and_the_app_share_one_sector_list():
    import json as j
    import pathlib
    from dealproof.sectors import WORDS
    code = (pathlib.Path(__file__).parent.parent / "apps_script" / "Code.gs").read_text(encoding="utf-8")
    assert all(f"[{j.dumps(sub)}, {j.dumps(words)}]" in code for _, sub, words in WORDS)
