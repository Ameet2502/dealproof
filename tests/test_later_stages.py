from datetime import date

import pytest
from fastapi.testclient import TestClient
from make_samples import ROOT_TERMS_DOC, TERMS
from test_dealproof import DECK, deck, fake, sign_in

from dealproof import fund, llm, pipeline, store, terms, web, worker
from dealproof.packs import india
from dealproof.schema import Page


def review(text, model=None):
    return terms.review([Page(file="t", number=1, text=text, role="termsheet")], india, model)


def levels(r):
    return {c["title"]: c["level"] for c in r["clauses"]}


def test_harsh_term_sheet():
    r = review("\n".join(TERMS))
    got = levels(r)
    for title in ("Liquidation preference", "Anti-dilution", "Exclusivity", "Founder liability"):
        assert got[title] == "unusual", title
    assert got["Type of share"] == got["Founder vesting"] == "usual"
    assert next(c["quote"] for c in r["clauses"] if c["title"] == "Exclusivity").endswith("from signing.")
    assert r["math"]["stake"] == 20 and len(r["math"]["problems"]) == 2
    assert "Information rights" in r["missing"] and "Founder liability" not in r["missing"]


def test_ordinary_term_sheet_raises_nothing():
    r = review(ROOT_TERMS_DOC)
    assert "unusual" not in levels(r).values(), r["clauses"]
    assert r["math"]["problems"] == [] and r["missing"] == []


def test_ai_fills_gaps_only_with_real_words():
    text = "The investor gets its money back first, 1x, non-participating. Nothing else is agreed."
    model = fake({"startup term sheet": {"clauses": [{"key": "liquidation", "quote": "The investor gets its money back first, 1x, non-participating."},
                                                       {"key": "board", "quote": "The investor controls the board."}]}})
    assert "Liquidation preference" in review(text)["missing"]
    got = review(text, model)
    assert levels(got)["Liquidation preference"] == "usual" and "Board seats" in got["missing"]


def test_critic_panel(monkeypatch):
    model = fake({"sceptical partner": {"summary": "", "against": ["Incumbents could copy this."], "must_be_true": []}})
    model.providers.append({"base_url": "http://ai", "model": "second", "key": ""})
    assert pipeline.run("X", [deck()], llm=model)["panel"] == []
    monkeypatch.setenv("CRITIC_PANEL", "1")
    assert [v["model"] for v in pipeline.run("X", [deck()], llm=model)["panel"]] == ["second"]
    assert isinstance(model, llm.LLM)


def test_alerts():
    today = date(2026, 12, 20)
    good = [{"month": "2026-11", "revenue": 5e6, "cash": 6e7, "burn": 3e6}, {"month": "2026-10", "revenue": 4.8e6, "burn": 3e6}]
    assert fund.alerts(good, today) == []
    bad = [{"month": "2026-11", "revenue": 3e6, "cash": 1.2e7, "burn": 4e6}, {"month": "2026-10", "revenue": 4e6, "burn": 3e6}, {"month": "2026-09", "revenue": 4.5e6}]
    text = " ".join(t for _, t in fund.alerts(bad, today))
    assert "3 months of cash" in text and "fell 25%" in text and "rose 33%" in text and "two updates in a row" in text
    assert "months old" in fund.alerts([{"month": "2026-06"}], today)[0][1]


def test_fund_maths():
    assert fund.xirr([(date(2024, 1, 1), -100), (date(2026, 1, 1), 121)]) == pytest.approx(10, abs=0.05)
    h = [{"cost": 2e7, "date": date(2023, 12, 20), "value": 5e7, "returned": 0}, {"cost": 1e7, "date": date(2024, 12, 20), "value": 0, "returned": 0}]
    s = fund.summary(h, date(2026, 12, 20))
    assert s["tvpi"] == pytest.approx(5 / 3) and s["dpi"] == 0 and s["irr"] == pytest.approx(21.1, abs=0.3)
    assert fund.summary([h[1] | {"date": date(2026, 9, 1)}], date(2026, 12, 20))["irr"] is None
    assert fund.xirr([(date(2024, 1, 1), -100)]) is None


def test_update_is_read_from_pasted_text():
    got = fund.from_text("Hi all,\nMRR was ₹28 lakh\nCash in bank of ₹1.5 Cr\nMonthly burn of ₹25 lakh\n268 paying customers\nTeam of 29", india)
    assert got == {"revenue": 2.8e6, "cash": 1.5e7, "burn": 2.5e6, "customers": 268, "employees": 29}


def test_portfolio_pages():
    with TestClient(web.app) as c:
        sign_in(c)
        r = c.post("/deals", data={"name": "Port Co"}, files=[("deck", ("deck.txt", DECK.encode()))])
        url = r.url.path
        while worker.work_once("t", None):
            pass
        c.post(url + "/evidence", files=[("termsheet", ("terms.txt", "\n".join(TERMS).encode()))])
        while worker.work_once("t", None):
            pass
        text = c.get(url).text
        assert "Full ratchet" in text and "Term sheet" in text and "Your investment" not in text
        c.post(url + "/decision", data={"decision": "invested"})
        assert "Your investment" in c.get(url).text
        ok = {"cost": "2,34,56,789", "when": "2024-01-10", "value": "6 crore", "basis": "Last round", "returned": ""}
        assert c.post(url + "/holding", data=ok).status_code == 200
        assert 'value="23456789"' in c.get(url).text  # exact, so saving again changes nothing
        assert c.post(url + "/holding", data=ok | {"cost": "lots"}).status_code == 400
        assert c.post(url + "/holding", data=ok | {"when": "2999-01-01"}).status_code == 400
        assert c.post(url + "/update", data={"month": "2026-13", "cash": "1 crore"}).status_code == 400
        assert c.post(url + "/update", data={"month": "2026-11"}).status_code == 400
        assert c.post(url + "/update", data={"month": "2026-11", "pasted": "Cash in bank of ₹1 Cr\nMonthly burn of ₹25 lakh", "burn": "20 lakh"}).status_code == 200
        c.post(url + "/update", data={"month": "2026-11", "cash": "80 lakh", "burn": "20 lakh"})  # same month replaces
        page = c.get("/portfolio").text
        assert "Port Co" in page and "4 months of cash" in page and "₹2.35 crore" in page
        c.post("/logout")
        sign_in(c, "beta-code")
        assert "Port Co" not in c.get("/portfolio").text
        assert c.post(url + "/holding", data=ok).status_code == 404 and c.post(url + "/update", data={"month": "2026-11", "cash": "1 crore"}).status_code == 404
        c.post("/logout")
        sign_in(c)
        c.post(url + "/delete")
        assert "Port Co" not in c.get("/portfolio").text
    assert store.portfolio("Alpha") == []
