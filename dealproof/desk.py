"""Pages for finding, ranking and contacting: dashboard, lead agent, queue, startups,
outreach, LPs, agents and fund settings. web.py holds sign-in, deals and the API."""
import csv
import io
import re
import threading
from functools import lru_cache
from urllib.parse import quote, urlencode

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from . import bridge, config, demo, digest, doctor, flow, founders, fund, lead, lps, market, outreach, packs, rank, safe_read, sectors, showcase, sourcing, store, tracxn
from .llm import LLMError

PACK = packs.load(config.COUNTRY_PACK)
router = APIRouter()
_busy, _busy_lock = set(), threading.Lock()
ROSTER = [  # agent, job, stage, needs
    ("Lead agent", "Reads your request and sends it to the right agent", "Run the desk", ""),
    ("Master flow", "Runs the sourcing agents in order and shows a trace", "Run the desk", ""),
    ("Scout", "Watches startup news and Hacker News for your themes", "Find", ""),
    ("Sourcing", "Reads Tracxn, Crunchbase or Excel lists into one table", "Find", ""),
    ("VC Daily link", "Brings in what VC Daily found, and sends the verdict back", "Find", ""),
    ("Web finder", "Finds startups on the web, each quoted from its source", "Find", "AI model and search key"),
    ("Tracxn agent", "Searches Tracxn with your own account", "Find", "A Tracxn plan with MCP"),
    ("Daily email", "Mails you new startups, founders, accounts, news and openings each morning", "Find", "A mailbox and a search key"),
    ("Trend watch", "Spots subsectors where funding and news are rising", "Rank", ""),
    ("Scorer", "Scores seven parameters and orders the queue", "Rank", ""),
    ("Market researcher", "Finds competitors and market facts with links", "Rank", "Search key"),
    ("First look", "Judges a startup without a deck, from public pages", "Check", "Search key"),
    ("Claim finder", "Lists every checkable claim in a deck", "Check", "Better with an AI model"),
    ("Records reader", "Reads accounts, returns and registers", "Check", "Better with an AI model"),
    ("Company matcher", "Makes sure the records belong to this company", "Check", ""),
    ("Verifier", "Compares each claim with the records", "Check", ""),
    ("Critic", "Argues against the deal", "Check", "Better with an AI model"),
    ("Founder check", "Confirms a founder's work history from public sources", "Check", "Search key"),
    ("Memo writer", "Next step, red flags and founder questions", "Decide", ""),
    ("Reference-call planner", "Writes call scripts and compares your notes", "Decide", ""),
    ("Term sheet reader", "Flags unusual clauses and checks the maths", "Decide", ""),
    ("Returns modeller", "Stake, multiple and IRR in three cases", "Decide", ""),
    ("Outreach", "Drafts emails to founders and LPs. You send each one", "Reach out", ""),
    ("LP finder", "Finds and ranks investors for your own fund", "Reach out", "Web search needs a key"),
    ("Portfolio monitor", "Runway, falling revenue and late updates", "Run the fund", ""),
    ("LP report writer", "Invested, value, TVPI, DPI and IRR", "Run the fund", ""),
]


def setup(app, page, team_of, rupees, model, links=None):
    """web.py hands over its helpers so both files share one sign-in and one look."""

    def back(url):
        return RedirectResponse(url, 303)

    def links_of(request):
        return links(request, team_of(request)) if links else None

    def one(request, startup_id):
        s = store.get_startup(team_of(request), startup_id)
        if not s:
            raise HTTPException(404)
        return s

    @lru_cache(maxsize=256)
    def ask_ai(text, names):
        brief = lead.understand(text, names)
        if not brief["intent"] and model:
            try:
                brief = lead.understand_with_ai(brief, model)
            except LLMError:
                pass
        return brief

    def path_of(team, rows):
        """How many startups stand at each step, from found to decided."""
        wrote, decisions, _ = store.progress(team)
        at = [bridge.stage(r, wrote, decisions) for r in rows]
        return [(x, at.count(x)) for x in bridge.STAGES]

    def alerts(team):
        out = []
        for c in store.portfolio(team):
            out += [{"name": c["name"], "id": c["id"], "level": lvl, "text": t} for lvl, t in fund.alerts(c["updates"])]
        return out

    def hot(trends):
        rows = [{"sector": k[0], "subsector": k[1] or "All " + (k[0] if k[0] == "AI" else k[0].lower()), **v} for k, v in trends.items() if v["score"] is not None]
        return sorted(rows, key=lambda r: -r["score"])

    @router.get("/", response_class=HTMLResponse)
    def home(request: Request, sector: str = ""):
        if config.PUBLIC and not request.session.get("team"):
            shown = showcase.rows(showcase.team())
            showcase.refresh(showcase.team())
            counts = {}
            for r in shown:
                counts[r["sector"]] = counts.get(r["sector"], 0) + 1
            return page(request, "showcase.html", n=len(shown), looked=sum(bool(r["look"]) for r in shown), sectors=sorted(counts.items(), key=lambda x: -x[1]), sector=sector,
                        rows=[r for r in shown if sector in ("", r["sector"])][:200])
        team = team_of(request)
        showcase.refresh(team)
        rows, trends = flow.ranked(team)
        profile = store.get_profile(team)
        counts = {}
        for r in rows:
            counts[r["sector"]] = counts.get(r["sector"], 0) + 1
        deals, total = store.list_deals(team, 1, 5)
        by = lambda st: sum(r["status"] == st for r in rows)
        return page(request, "dashboard.html", top=[r for r in rows if r["status"] == "new"][:6], n=len(rows), waiting_n=by("new"), short=by("shortlisted"), passed=by("passed"),
                    sectors=sorted(counts.items(), key=lambda x: -x[1]), hot=hot(trends)[:6], deals=deals, deals_n=total, alerts=alerts(team)[:5], profile=profile,
                    flow_run=profile.get("last_flow"), running=team in _busy, drafts=len(store.list_drafts(team, "draft")), leads=store.list_leads(team)[:4],
                    path=path_of(team, rows), PARTS=rank.PARTS, waiting=team in _busy or any(d.status in ("queued", "running") for d in deals), has_demo=any(r["demo"] for r in rows))

    @router.post("/flow")
    def start_flow(request: Request):
        team = team_of(request)
        with _busy_lock:
            if team in _busy:
                return back("/")
            _busy.add(team)

        def work():
            try:
                flow.run(team, model)
            finally:
                _busy.discard(team)
        threading.Thread(target=work, daemon=True).start()
        return back("/")

    @router.post("/demo")
    def demo_on(request: Request, remove: str = Form("")):
        (demo.remove if remove else demo.load)(team_of(request))
        return back("/")

    # -------------------------------------------------------- lead agent
    @router.get("/ask", response_class=HTMLResponse)
    def ask(request: Request, q: str = ""):
        team, q = team_of(request), q.strip()[:500]
        rows, trends = flow.ranked(team)
        if not q:
            return page(request, "ask.html", q="", brief=None)
        brief = ask_ai(q, tuple(r["name"] for r in rows))
        named = next((r for r in rows if r["name"] == brief["name"]), None)
        hits, dropped = [], []
        if brief["intent"] == "find":
            hits, dropped = lead.search(rows, brief)
        elif brief["intent"] == "queue":
            hits = [r for r in rows if r["status"] == "new" and lead.passes(r, brief)][:10]
        elif brief["intent"] == "market":
            hits = [r for r in rows if brief["sectors"] and lead.passes(r, {"sectors": brief["sectors"]})]
        elif named:
            hits = [named]
        people = sorted((dict(c, fit=lps.fit(c, store.get_profile(team))) for c in store.list_contacts(team, "lp")), key=lambda c: -c["fit"][0])[:8] if brief["intent"] == "lps" else []
        return page(request, "ask.html", q=q, brief=brief, label=lead.LABEL.get(brief["intent"]), hits=hits[:60], more=max(0, len(hits) - 60), dropped=dropped, named=named, people=people,
                    hot=hot(trends)[:8] if brief["intent"] in ("trends", "market") else [], alerts=alerts(team) if brief["intent"] == "portfolio" else [], web_on=market.enabled(), PARTS=rank.PARTS)

    @router.post("/ask/web", response_class=HTMLResponse)
    def ask_web(request: Request, q: str = Form("")):
        team, q = team_of(request), q.strip()[:500]
        if not market.enabled():
            raise HTTPException(400, "Web search needs a search key, such as Tavily or Exa, in .env.")
        brief = ask_ai(q, tuple(s["name"] for s in store.list_startups(team)))
        try:
            if brief["intent"] == "find":
                found, results = lead.from_web(brief, model)
                added, updated = store.save_startups(team, found, "Web") if found else (0, 0)
                names = {sourcing.key_of(f["name"]) for f in found}
                rows = [r for r in flow.ranked(team)[0] if sourcing.key_of(r["name"]) in names]
                return page(request, "web.html", q=q, hits=rows, added=added, points=[], links=[{"title": r["title"], "url": r["url"]} for r in results], PARTS=rank.PARTS)
            points, links = lead.web_answer(q, model)
        except (httpx.HTTPError, LLMError) as exc:
            raise HTTPException(503, f"The web search didn't finish ({type(exc).__name__}). Try again in a minute.") from exc
        return page(request, "web.html", q=q, hits=[], added=0, points=points, links=links, PARTS=rank.PARTS)

    @router.post("/ask/watch")
    def watch(request: Request, q: str = Form("")):
        team, brief = team_of(request), lead.understand(q[:500])
        words = [w for full in brief["sectors"] for s, b, ws in sectors.WORDS if full in (s, f"{s} / {b}") for w in ws[:4]]
        old = store.get_thesis(team)
        merged = list(dict.fromkeys([w.strip() for w in (old["want"] or "").split(",") if w.strip()] + words))
        store.set_thesis(team, ", ".join(merged)[:1000], old["avoid"] or "")
        return back("/scout")

    # ------------------------------------------------- queue and startups
    @router.get("/queue", response_class=HTMLResponse)
    def queue(request: Request, sector: str = "", stage: str = "", status: str = "new", sort: str = "priority", said: str = ""):
        team = team_of(request)
        rows, _ = flow.ranked(team)
        everything = rows
        if status in ("new", "shortlisted", "passed"):
            rows = [r for r in rows if r["status"] == status]
        if sector:
            rows = [r for r in rows if sector in (r["sector"], f"{r['sector']} / {r['subsector']}")]
        if stage:
            rows = [r for r in rows if rank.stage_of(r.get("stage")) == stage]
        if sort in rank.PARTS:
            rows = sorted(rows, key=lambda r: -(r["rating"]["parts"][sort]["score"] if r["rating"]["parts"][sort]["score"] is not None else -1))
        profile = store.get_profile(team)
        return page(request, "queue.html", shown=rows[:200], total=len(rows), all_n=len(everything), sector=sector, stage=stage, show=status, sort=sort, MAP=sectors.MAP,
                    STAGES=rank.STAGES, PARTS=rank.PARTS, said=said[:300], learned=flow.suggest_weights(everything, profile.get("weights") or rank.DEFAULT))

    @router.get("/queue.csv")
    def queue_csv(request: Request):
        rows, _ = flow.ranked(team_of(request))
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Rank", "Startup", "Sector", "Subsector", "Stage", "City", "Score", "Data known %", *[v[0] for v in rank.PARTS.values()], "Status", "Why review", "Source"])
        safe = lambda v: "'" + v if isinstance(v, str) and v.startswith(tuple("=+-@\t\r")) else v  # stops spreadsheet formulas
        for i, r in enumerate(rows, 1):
            w.writerow([safe(x) for x in [i, r["name"], r["sector"], r["subsector"], r.get("stage", ""), r.get("city", ""), r["rating"]["total"] if r["rating"]["sure"] else "", r["rating"]["known"],
                                          *[p["score"] if p["score"] is not None else "" for p in r["rating"]["parts"].values()], r["status"], "; ".join(t for _, t in r["rating"]["review"]), r["source"]]])
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="review-queue.csv"'})

    @router.post("/import")
    async def bring_in(request: Request, sheet: UploadFile = File(...), rate: str = Form(""), source: str = Form("")):
        team = team_of(request)
        data = await sheet.read(config.MAX_FILE_MB * 1024 * 1024 + 1)
        if len(data) > config.MAX_FILE_MB * 1024 * 1024:
            raise HTTPException(400, f"That file is larger than {config.MAX_FILE_MB} MB.")
        try:
            usd = float(rate) if rate.strip() else None
            if usd is not None and not 20 < usd < 500:
                raise HTTPException(400, "Rupees per dollar should be a number such as 88.")
            if (sheet.filename or "").lower().endswith(".xlsx"):
                try:
                    safe_read.check_zip(data)
                except ValueError as exc:
                    raise HTTPException(400, f"That file can't be used: {exc}.") from exc
            items, notes = await run_in_threadpool(sourcing.read, sheet.filename or "", data, usd)
        except sourcing.BadFile as exc:
            raise HTTPException(400, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, "Rupees per dollar should be a number such as 88.") from exc
        added, updated = await run_in_threadpool(store.save_startups, team, items, re.sub(r"\s+", " ", source).strip()[:60] or "Imported list")
        return back("/queue?said=" + quote(" ".join([f"{added} startups added, {updated} updated.", *notes])))

    @router.get("/startups/{startup_id}", response_class=HTMLResponse)
    def startup(request: Request, startup_id: str):
        if config.PUBLIC and not request.session.get("team"):
            s = next((r for r in showcase.rows(showcase.team()) if r["id"] == startup_id), None)
            if not s:
                raise HTTPException(404)
            return page(request, "showcase_one.html", s=s)
        team, s = team_of(request), one(request, startup_id)
        rows, _ = flow.ranked(team)
        place = next((i for i, r in enumerate(rows, 1) if r["id"] == startup_id), 0)
        peers = [r for r in rows if r["subsector"] == s["subsector"] and r["sector"] == s["sector"] and r["id"] != startup_id][:5]
        return page(request, "startup.html", s=rows[place - 1], place=place, n=len(rows), peers=peers, PARTS=rank.PARTS, weights=store.get_profile(team).get("weights") or rank.DEFAULT,
                    checks=store.founder_checks(team, startup_id), keep=founders.KEEP_DAYS, web_on=market.enabled(),
                    drafts=[d for d in store.list_drafts(team) if d["contact"].get("startup_id") == startup_id])

    @router.post("/startups/{startup_id}/review")
    def review(request: Request, startup_id: str, status: str = Form(...), reason: str = Form(""), then: str = Form("")):
        if status not in ("new", "shortlisted", "passed"):
            raise HTTPException(400, "Unknown choice")
        if not store.review_startup(team_of(request), startup_id, status, reason.strip()):
            raise HTTPException(404)
        return back("/queue" if then == "queue" else f"/startups/{startup_id}")

    @router.post("/startups/{startup_id}/look")
    def first_look(request: Request, startup_id: str):
        one(request, startup_id)
        if not market.enabled():
            raise HTTPException(400, "A first look needs a web search key, such as Tavily.")
        try:
            bridge.look(team_of(request), startup_id, again=True)
        except bridge.Busy as exc:
            raise HTTPException(429, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(503, "The search service didn't answer. Try again in a few minutes.") from exc
        return back(f"/startups/{startup_id}#look")

    @router.post("/vcdaily")
    def from_vc_daily(request: Request):
        try:
            added, updated = bridge.pull(team_of(request))
        except httpx.HTTPError as exc:
            raise HTTPException(503, "VC Daily didn't answer. Try again in a few minutes.") from exc
        return back("/queue?said=" + quote(f"From VC Daily: {added} startups added, {updated} updated."))

    @router.post("/startups/{startup_id}/remove")
    def forget(request: Request, startup_id: str):
        store.forget_startup(team_of(request), startup_id)
        return back("/queue")

    @router.post("/startups/{startup_id}/founder")
    def founder(request: Request, startup_id: str, name: str = Form(""), bio: str = Form(""), told: str = Form(""), directorships: str = Form(""), disqualified: str = Form("")):
        team, s = team_of(request), one(request, startup_id)
        if told != "yes":
            raise HTTPException(400, "Tick the box to confirm the founder knows you're doing diligence.")
        if len(name.split()) < 2:
            raise HTTPException(400, "Enter the founder's full name.")
        report = founders.run(name[:120], s["name"], bio[:1500], int(directorships) if directorships.isdigit() else None, disqualified == "yes")
        store.save_founder_check(team, startup_id, name.strip(), report)
        return back(f"/startups/{startup_id}#founder")

    @router.post("/founder-checks/{check_id}/delete")
    def founder_delete(request: Request, check_id: str, startup_id: str = Form("")):
        store.delete_founder_check(team_of(request), check_id)
        return back(f"/startups/{startup_id}#founder" if re.fullmatch(r"[0-9a-f]{32}", startup_id) else "/queue")

    # ---------------------------------------------------------- outreach
    @router.get("/outreach", response_class=HTMLResponse)
    def outreach_page(request: Request):
        team = team_of(request)
        drafts = store.list_drafts(team)
        for d in drafts:
            d["stop"] = outreach.problems(team, d) if d["status"] == "draft" else []
            d["mailto"] = outreach.mailto(d)
        return page(request, "outreach.html", drafts=drafts, due=outreach.due_followups(team), box=outreach.way(), on=outreach.is_on(team), daily=outreach.DAILY, blocked=sorted(store.blocked(team)))

    @router.post("/outreach-switch")
    def outreach_switch(request: Request, on: str = Form(""), sure: str = Form("")):
        if on == "yes" and sure != "yes":
            raise HTTPException(400, "Tick the box first, so nobody switches it on by accident.")
        try:
            outreach.switch(team_of(request), on == "yes")
        except outreach.CantSend as exc:
            raise HTTPException(400, str(exc)) from exc
        return back("/outreach")

    @router.post("/outreach/draft")
    def draft(request: Request, startup_id: str = Form(""), contact_id: str = Form(""), person: str = Form(""), email: str = Form(""), step: int = Form(1)):
        team, s = team_of(request), None
        if startup_id:
            s = one(request, startup_id)
            if outreach.conflict(store.get_profile(team), s):
                raise HTTPException(400, outreach.RIVAL)
            contact_id = store.save_contact(team, "founder", f"{person.strip() or 'Founder'} ({s['name']})"[:180], email.strip()[:200], startup_id, person=person.strip()[:100])
        contact = store.get_contact(team, contact_id)
        if not contact:
            raise HTTPException(404)
        s = s or (store.get_startup(team, contact["startup_id"]) if contact.get("startup_id") else None)
        subject, body = outreach.write(contact, store.get_profile(team), s, 2 if step == 2 else 1, model)
        store.add_draft(team, contact_id, subject, body, 2 if step == 2 else 1)
        return back("/outreach")

    @router.post("/outreach/{draft_id}")
    def draft_act(request: Request, draft_id: str, act: str = Form(...), subject: str = Form(""), body: str = Form(""), email: str = Form("")):
        team = team_of(request)
        d = store.get_draft(team, draft_id)
        if not d:
            raise HTTPException(404)
        if act in ("save", "send", "sent") and d["status"] == "draft":
            if body.strip():
                store.edit_draft(team, draft_id, outreach.one_line(subject)[:200] or d["subject"], body.strip()[:5000])
            if email.strip():
                store.save_contact(team, d["contact"]["kind"], d["contact"]["name"], email.strip()[:200])
        if act == "send":
            try:
                outreach.send(team, draft_id)
            except outreach.CantSend as exc:
                raise HTTPException(400, str(exc)) from exc
        elif act == "sent":
            stop = outreach.problems(team, store.get_draft(team, draft_id))
            if stop:
                raise HTTPException(400, " ".join(stop))
            store.move_draft(team, draft_id, "draft", "sent", stamp=True)
        elif act == "replied":
            store.move_draft(team, draft_id, "sent", "replied")
        elif act == "stop":
            if d["contact"].get("email"):
                store.block(team, d["contact"]["email"])
            store.move_draft(team, draft_id, d["status"], "closed")
        elif act == "drop":
            store.move_draft(team, draft_id, "draft", "closed")
        return back("/outreach")

    # --------------------------------------------------------------- LPs
    @router.get("/lps", response_class=HTMLResponse)
    def lp_page(request: Request):
        team = team_of(request)
        profile = store.get_profile(team)
        people = sorted((dict(c, fit=lps.fit(c, profile)) for c in store.list_contacts(team, "lp")), key=lambda c: (-c["fit"][0], c["name"]))
        return page(request, "lps.html", people=people, profile=profile, web_on=market.enabled(), ai_on=bool(model))

    @router.post("/lps")
    def lp_add(request: Request, name: str = Form(""), type: str = Form(""), focus: str = Form(""), email: str = Form(""), cheque: str = Form(""), act: str = Form("add")):
        team = team_of(request)
        if act == "start":
            for x in lps.SEED:
                store.save_contact(team, "lp", x["name"], **{k: v for k, v in x.items() if k != "name"})
        elif act == "web":
            if not market.enabled() or not model:
                raise HTTPException(400, "Finding LPs on the web needs a search key and an AI model in .env.")
            try:
                found, _ = lps.find(store.get_profile(team), model)
            except (httpx.HTTPError, LLMError) as exc:
                raise HTTPException(503, f"The web search didn't finish ({exc.__class__.__name__}). Try again in a minute.") from exc
            for x in found:
                store.save_contact(team, "lp", x["name"], type=x["type"], why=x["why"], url=x["url"])
        else:
            if len(name.strip()) < 3:
                raise HTTPException(400, "Enter the LP's name.")
            store.save_contact(team, "lp", name.strip()[:150], email.strip()[:200], type=type.strip()[:80], focus=focus.strip()[:200], cheque_max=rupees(cheque, "usual cheque", 0.0) or None)
        return back("/lps")

    # ---------------------------------------------------- agents, settings
    @router.get("/agents", response_class=HTMLResponse)
    def agents(request: Request, said: str = ""):
        team = team_of(request)
        to = config.env("VC_DIGEST_TO")
        return page(request, "agents.html", roster=ROSTER, checks=getattr(router, "last_check", None), services=market.services(), model_name=model.name if model else "",
                    tracxn_on=tracxn.connected(team), digest_to=to, digest_ready=bool(to and outreach.mailbox()), digest_said=said[:300])

    @router.post("/digest")
    def digest_now(request: Request):
        team = team_of(request)
        try:
            said = digest.send(team, model)
        except Exception as exc:
            raise HTTPException(503, f"The daily email wasn't sent ({type(exc).__name__}). Check the mailbox settings, then try again.") from exc
        return back("/agents?said=" + quote(said))

    @router.post("/tracxn/connect")
    def tracxn_connect(request: Request):
        team = team_of(request)
        try:
            url = tracxn.begin(team, str(request.base_url).rstrip("/") + "/tracxn/back")
            return page(request, "step.html", title="Sign in on Tracxn", text="You'll sign in on Tracxn's own site, then come back here. This app never sees your password.", url=url, label="Continue to Tracxn")
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise HTTPException(503, "Tracxn's sign-in page didn't open. Check that your plan includes MCP access, then try again.") from exc

    @router.get("/tracxn/back", response_class=HTMLResponse)
    def tracxn_back(request: Request, code: str = "", state: str = "", error: str = ""):
        # The session cookie isn't sent when another site leads here, so one more click finishes it.
        return page(request, "step.html", title="Almost done", text="Tracxn sent you back.", url="/tracxn/done?" + urlencode({"code": code, "state": state, "error": error}), label="Finish connecting")

    @router.get("/tracxn/done")
    def tracxn_done(request: Request, code: str = "", state: str = "", error: str = ""):
        team = team_of(request)
        if error or not code:
            raise HTTPException(400, "Tracxn didn't connect, because the sign-in was cancelled or refused.")
        try:
            tracxn.finish(team, code, state)
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise HTTPException(400, str(exc) if isinstance(exc, tracxn.NotConnected) else "Tracxn's sign-in didn't finish. Try again.") from exc
        return back("/agents")

    @router.post("/tracxn/disconnect")
    def tracxn_off(request: Request):
        tracxn.disconnect(team_of(request))
        return back("/agents")

    @router.post("/agents/check")
    def agents_check(request: Request):
        team_of(request)
        router.last_check = {"rows": {r["agent"]: r for r in doctor.check()}, "at": store.now()}
        return back("/agents")

    @router.get("/fund", response_class=HTMLResponse)
    def fund_page(request: Request, saved: str = ""):
        p = store.get_profile(team_of(request))
        return page(request, "fund.html", p=p, weights=p.get("weights") or rank.DEFAULT, PARTS=rank.PARTS, MAP=sectors.MAP, STAGES=rank.STAGES, saved=bool(saved), links=links_of(request), stored=store.stored_mb(), limit=config.STORAGE_MB)

    @router.post("/fund")
    async def fund_save(request: Request):
        team, form = team_of(request), await request.form()
        old = store.get_profile(team)
        text = lambda k, n: outreach.one_line(form.get(k))[:n]
        weights = {}
        for k in rank.PARTS:
            raw = str(form.get(f"w_{k}") or "0")
            weights[k] = min(100, int(raw)) if raw.isdigit() else rank.DEFAULT[k]
        if not sum(weights.values()):
            raise HTTPException(400, "Give at least one parameter some weight.")
        picked = [x for x in form.getlist("sectors") if sectors.exists(*x.split(" / ", 1))]
        store.save_profile(team, old | {
            "fund": text("fund", 120), "sender": text("sender", 100), "pitch": text("pitch", 240), "fund_size": rupees(str(form.get("fund_size") or ""), "fund size", 0.0) or None,
            "own_sector": text("own_sector", 80) if sectors.exists(*text("own_sector", 80).split(" / ", 1)) else "",
            "sectors": picked, "stages": [x for x in form.getlist("stages") if x in rank.STAGES],
            "cities": [lead.city(c)[:40] for c in str(form.get("cities") or "").split(",") if c.strip()][:20],
            "cheque_min": rupees(str(form.get("cheque_min") or ""), "smallest cheque", 0.0) or None, "cheque_max": rupees(str(form.get("cheque_max") or ""), "largest cheque", 0.0) or None, "weights": weights})
        return back("/fund?saved=1")

    @router.post("/fund/learn")
    def fund_learn(request: Request):
        team = team_of(request)
        p, rows = store.get_profile(team), flow.ranked(team)[0]
        new = flow.suggest_weights(rows, p.get("weights") or rank.DEFAULT)
        if new:
            store.save_profile(team, p | {"weights": new})
        return back("/queue")

    app.include_router(router)
