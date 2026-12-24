"""Emails to founders: built, off by default, one press for each email."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from dealproof import outreach, store, web

LINE = "https://script.google.com/macros/s/ABC_d-1/exec|" + "k" * 64


@pytest.fixture
def team(monkeypatch, request):
    name = "Send " + request.node.name[:40]
    store.setup()
    monkeypatch.setitem(web.TEAMS, "send-code-" + request.node.name, name)
    store.save_startups(name, [{"name": "Paydesk", "sector": "Fintech", "subsector": "Payments"}, {"name": "Vakily", "about": "case tracking", "sector": "Education and law", "subsector": "Law"}], "List")
    store.save_profile(name, {"fund": "IIC, IIT Kharagpur", "sender": "Ameet"})
    return name


def draft(team, startup="Paydesk", body="A short note."):
    sid = next(s["id"] for s in store.list_startups(team) if s["name"] == startup)
    cid = store.save_contact(team, "founder", f"Asha ({startup})", f"asha@{startup.lower()}.example", startup_id=sid, person="Asha")
    store.add_draft(team, cid, "Hello", body)
    return next(d["id"] for d in store.list_drafts(team, "draft") if d["contact"]["startup_id"] == sid)


def fake(monkeypatch, answer=None, fail=False):
    sent, real = [], outreach.ask_relay

    def reply(r):
        if fail:
            raise httpx.ReadTimeout("slow")
        sent.append(json.loads(r.content))
        return httpx.Response(200, json=answer or {"ok": True})
    monkeypatch.setattr(outreach, "ask_relay", lambda m, client=None: real(m, httpx.Client(transport=httpx.MockTransport(reply))))
    return sent


def test_nothing_goes_out_until_someone_switches_it_on(team, monkeypatch):
    sent, did = fake(monkeypatch), draft(team)
    with pytest.raises(outreach.CantSend, match="No mailbox"):
        outreach.send(team, did)
    with pytest.raises(outreach.CantSend, match="No sending address"):
        outreach.switch(team, True)
    monkeypatch.setenv("VC_MAIL_RELAY", LINE)
    monkeypatch.setenv("VC_MAIL_FROM", "iic@example.com")
    with pytest.raises(outreach.CantSend, match="switched off"):
        outreach.send(team, did)
    assert not sent
    code = next(c for c, n in web.TEAMS.items() if n == team)
    with TestClient(web.app) as c:
        c.post("/login", data={"code": code})
        text = c.get("/outreach").text
        assert "Sending from DealProof: off" in text and "Send this email" not in text and "Open in email" in text and "k" * 64 not in text
        assert c.post(f"/outreach/{did}", data={"act": "send"}).status_code == 400 and not sent
        assert c.post("/outreach-switch", data={"on": "yes"}).status_code == 400, "the box must be ticked"
        c.post("/outreach-switch", data={"on": "yes", "sure": "yes"})
        assert "Send this email" in c.get("/outreach").text and "Switched sending on or off" in c.get("/activity").text
        c.post(f"/outreach/{did}", data={"act": "send"})
        assert [(m["to"], m["name"], m["id"]) for m in sent] == [("asha@paydesk.example", "Ameet", did)]
        c.post(f"/outreach/{did}", data={"act": "send"})
        assert len(sent) == 1
        c.post("/outreach-switch", data={"on": ""})
        assert not outreach.is_on(team)


def test_a_new_address_switches_it_off_again(team, monkeypatch):
    monkeypatch.setenv("VC_MAIL_RELAY", LINE)
    monkeypatch.setenv("VC_MAIL_FROM", "iic@example.com")
    outreach.switch(team, True)
    assert outreach.is_on(team)
    monkeypatch.setenv("VC_MAIL_FROM", "other@example.com")
    assert not outreach.is_on(team)
    monkeypatch.setenv("VC_MAIL_RELAY", "https://evil.example/exec|key")
    assert outreach.relay() is None


@pytest.mark.parametrize("answer, fail, said", [({"error": "The mailer is switched off in its own Google account."}, False, "own Google account"), (None, True, "Sent folder")])
def test_a_refused_or_silent_mailer_keeps_the_draft(team, monkeypatch, answer, fail, said):
    monkeypatch.setenv("VC_MAIL_RELAY", LINE)
    outreach.switch(team, True)
    fake(monkeypatch, answer, fail)
    did = draft(team)
    with pytest.raises(outreach.CantSend, match=said):
        outreach.send(team, did)
    assert store.get_draft(team, did)["status"] == "draft"


def test_no_emails_to_startups_that_compete_with_you(team):
    store.save_profile(team, store.get_profile(team) | {"own_sector": "Education and law / Law"})
    by = {s["name"]: s for s in store.list_startups(team)}
    assert outreach.problems(team, store.get_draft(team, draft(team, "Vakily"))) == [outreach.RIVAL]
    assert not outreach.problems(team, store.get_draft(team, draft(team)))
    code = next(c for c, n in web.TEAMS.items() if n == team)
    with TestClient(web.app) as c:
        c.post("/login", data={"code": code})
        r = c.post("/outreach/draft", data={"startup_id": by["Vakily"]["id"], "email": "a@v.example"})
        assert r.status_code == 400 and "no stake" in r.text
