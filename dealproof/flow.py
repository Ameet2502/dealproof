"""Master flow: runs the sourcing agents in order and keeps a trace of each step.
A step that fails is recorded and skipped. It never stops the others."""
import logging
import time
from datetime import date

from . import bridge, firstlook, fund, market, outreach, packs, rank, scout, store
from .config import COUNTRY_PACK

log = logging.getLogger("dealproof")
TOP = 5  # startups that get the slower, costlier steps


def ranked(team):
    """The live queue: every startup, scored for this team."""
    rows, profile = store.list_startups(team), store.get_profile(team)
    news = []
    for n in store.news():
        try:
            news.append((n["sector"], n["subsector"], date.fromisoformat(n["day"])))
        except ValueError:
            pass
    trends = rank.trends(rows, news)
    return rank.queue(rows, profile, trends, profile.get("weights")), trends


def suggest_weights(rows, current):
    """Learn from decisions: which parameters separate what you shortlist from what you pass on?"""
    yes, no = [r for r in rows if r["status"] == "shortlisted"], [r for r in rows if r["status"] == "passed"]
    if len(yes) < 5 or len(no) < 5:
        return None
    gap = {}
    for k in rank.PARTS:
        a = [r["rating"]["parts"][k]["score"] for r in yes if r["rating"]["parts"][k]["score"] is not None]
        b = [r["rating"]["parts"][k]["score"] for r in no if r["rating"]["parts"][k]["score"] is not None]
        gap[k] = max(0.0, sum(a) / len(a) - sum(b) / len(b)) if a and b else 0.0
    total, now = sum(gap.values()), sum(current.values()) or 1
    if not total:
        return None
    new = {k: round((current[k] / now * 0.5 + gap[k] / total * 0.5) * 100) for k in rank.PARTS}
    return new if any(abs(new[k] - current[k] / now * 100) >= 5 for k in new) else None


def run(team, model=None, client=None):
    trace, facts = [], {}

    def step(agent, job):
        begin = time.monotonic()
        try:
            said, state = job(), "done"
        except Skip as exc:
            said, state = str(exc), "skipped"
        except Exception as exc:
            log.exception("master flow step %s failed", agent)
            said, state = f"Stopped by an error ({type(exc).__name__}). The other steps carried on.", "failed"
        trace.append({"agent": agent, "state": state, "said": said, "ms": round((time.monotonic() - begin) * 1000)})

    def do_scout():
        if not (store.get_thesis(team)["want"] or "").strip():
            raise Skip("Add themes on the Scout page to watch the news")
        n = scout.run(team, model, client)
        bad = store.get_thesis(team)["problems"]
        return f"{n} new lead(s) in the news" + (f". Couldn't reach {bad}" if bad else "")

    def do_link():
        if client or bridge.ENV_OFF:
            raise Skip("Turned off")
        added, updated = bridge.pull(team)
        return f"{added} startups added from VC Daily, {updated} updated"

    def do_look():
        if not (market.enabled() or client):
            raise Skip("Needs a search key, such as Tavily or Exa")
        todo = facts.get("look", [])
        if not todo:
            raise Skip("Nothing new in your sectors needs a look")
        said = [(r["name"], bridge.look(team, r["id"], client)["verdict"]) for r in todo]
        return "; ".join(f"{n}: {v.lower()}" for n, v in said)

    def do_rank():
        facts["rows"], facts["trends"] = ranked(team)
        if not facts["rows"]:
            raise Skip("No startups yet. Import a list or load the demo")
        return f"{len(facts['rows'])} startups scored on {len(rank.PARTS)} parameters"

    def do_trends():
        hot = sorted(((k, v) for k, v in facts.get("trends", {}).items() if v["score"] is not None), key=lambda x: -x[1]["score"])
        if not hot:
            raise Skip("Not enough news or funding dates yet")
        return "Heating up: " + ", ".join(k[1] or k[0] for k, v in hot[:3] if v["score"] >= 55) if hot[0][1]["score"] >= 55 else "No sector stands out"

    def do_review():
        facts["top"] = [r for r in facts.get("rows", []) if r["status"] == "new"][:TOP]
        want = store.get_profile(team).get("sectors")
        facts["look"] = [r for r in facts.get("rows", []) if r["status"] == "new" and not r["demo"] and not r.get("deal_id") and (not want or r.get("sector") in want or f"{r.get('sector')} / {r.get('subsector')}" in want)
                         and not firstlook.is_fresh(r.get("look") or {})][:TOP]
        if not facts["top"]:
            raise Skip("Nothing is waiting for review")
        return "Review first: " + ", ".join(r["name"] for r in facts["top"])

    def do_market():
        if not (market.enabled() or client):
            raise Skip("Needs a search key, such as Tavily or Exa")
        todo = [r for r in facts.get("top", []) if r.get("competitors") is None and r.get("about")][:3]
        if not todo:
            raise Skip("Nothing needed looking up")
        done = 0
        for r in todo:
            found = market.run(r["about"][:120], packs.load(COUNTRY_PACK).NAME, model, client)
            if found["competitors"]:
                store.save_startups(team, [{"name": r["name"], "competitors": len(found["competitors"])}], "Web")
                done += 1
        return f"Competitors looked up for {done} of {len(todo)}"

    def do_outreach():
        profile, made = store.get_profile(team), 0
        have = {d["contact"].get("startup_id") for d in store.list_drafts(team)}
        for r in [r for r in facts.get("rows", []) if r["status"] == "shortlisted" and r["id"] not in have and not outreach.conflict(profile, r)][:TOP]:
            person = (r.get("founders") or "").split(",")[0].strip()
            cid = store.save_contact(team, "founder", f"{person or 'Founder'} ({r['name']})", startup_id=r["id"], demo=r["demo"], person=person)
            subject, body = outreach.write(store.get_contact(team, cid), profile, r, llm=model)
            store.add_draft(team, cid, subject, body)
            made += 1
        due = len(outreach.due_followups(team))
        if not made and not due:
            raise Skip("No shortlisted startup is waiting for an email")
        return f"{made} draft(s) written for you to check" + (f", {due} follow-up(s) due" if due else "")

    def do_portfolio():
        held = store.portfolio(team)
        if not held:
            raise Skip("No investments entered")
        flagged = [h["name"] for h in held if fund.alerts(h["updates"])]
        return f"{len(flagged)} of {len(held)} companies need attention" + (": " + ", ".join(flagged[:3]) if flagged else "")

    for agent, job in (("Scout", do_scout), ("VC Daily link", do_link), ("Scorer", do_rank), ("Trend watch", do_trends), ("Review queue", do_review), ("First look", do_look),
                       ("Market researcher", do_market), ("Outreach", do_outreach), ("Portfolio monitor", do_portfolio)):
        step(agent, job)
    result = {"at": store.now().isoformat(timespec="seconds"), "steps": trace}
    profile = store.get_profile(team)
    store.save_profile(team, profile | {"last_flow": result})
    return result


class Skip(Exception):
    """A step that had nothing to do. Not an error."""
