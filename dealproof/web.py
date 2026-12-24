"""The website and the API."""
import asyncio
import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
import time
from base64 import urlsafe_b64encode
from contextlib import asynccontextmanager
from datetime import date
from functools import wraps
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

from . import backup, bridge, config, desk, fund, ingest, llm, market, packs, returns, sourcing, store, worker

HERE = Path(__file__).parent
TEAMS = config.teams()
if not TEAMS:
    code = secrets.token_urlsafe(9)
    TEAMS = {code: "My workspace"}
    print(f"\n  Your sign-in code for this run: {code}\n  Set TEAMS in .env to keep a permanent one.\n", flush=True)


@asynccontextmanager
async def lifespan(app):
    store.setup()
    stop, _ = worker.start(config.WORKERS) if config.WORKERS else (None, None)
    yield
    if stop:
        stop.set()


app = FastAPI(title="DealProof", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


class Gate:
    """Turns away oversized uploads, and anyone not signed in, before the file is taken in. Also keeps the activity log."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] == "/login":
            return await self.app(scope, receive, send)
        headers, limit = {k: v for k, v in scope["headers"]}, (config.MAX_DEAL_MB + 1) * 1024 * 1024
        api, team = scope["path"].startswith("/api/"), scope.get("session", {}).get("team")
        if not api and team not in TEAMS.values():
            return await RedirectResponse("/login", 303)(scope, receive, send)
        if api:
            try:
                team_of(Request(scope))
            except HTTPException as exc:
                return await JSONResponse({"detail": exc.detail}, exc.status_code)(scope, receive, send)
        too_big = JSONResponse({"detail": f"Send at most {config.MAX_DEAL_MB} MB at a time."}, 413)
        size = headers.get(b"content-length", b"0")
        if not size.isdigit() or int(size) > limit:
            return await too_big(scope, receive, send)
        got, status = 0, [0]

        async def counted():
            nonlocal got
            message = await receive()
            got += len(message.get("body", b""))
            if got > limit:
                raise HTTPException(413, f"Send at most {config.MAX_DEAL_MB} MB at a time.")
            return message

        async def watch(message):
            if message["type"] == "http.response.start":
                status[0] = message["status"]
            await send(message)
        who = scope.get("session", {}).get("who") or "Team"
        await self.app(scope, counted, watch)
        if team and status[0] in (200, 303):
            await run_in_threadpool(note_down, team, who, scope["path"])


def note_down(team, who, path):
    what, link = next(((text, "/" + "/".join(path.split("/")[1:3]) if "{" in shape else "") for shape, text in ACTIONS if re.fullmatch(re.sub(r"\{\w+\}", "[^/]+", shape), path)), ("Changed " + path[:80], ""))
    try:
        if link and "Deleted" not in what:
            kind, key = link.strip("/").split("/")
            name = store.name_of(team, kind, key)
            what = f"{what}: {name}" if name else what
        store.record(team, who, what, "" if "eleted" in what or not link.startswith(("/deals", "/startups")) else link)
    except Exception:
        logging.getLogger("dealproof").exception("activity log")


ACTIONS = [("/deals", "Uploaded a deck"), ("/deals/{id}/evidence", "Added evidence to a deal"), ("/deals/{id}/decision", "Changed the decision on a deal"), ("/deals/{id}/delete", "Deleted a deal"),
           ("/deals/{id}/holding", "Changed an investment"), ("/deals/{id}/update", "Added a company update"), ("/startups/{id}/review", "Reviewed a startup"), ("/startups/{id}/remove", "Deleted a startup"),
           ("/startups/{id}/founder", "Ran a founder check"), ("/founder-checks/{id}/delete", "Deleted a founder check"), ("/outreach-switch", "Switched sending on or off"), ("/outreach/draft", "Wrote an email draft"), ("/outreach/{id}", "Changed or sent an email draft"),
           ("/vcdaily", "Brought in the list from VC Daily"), ("/startups/{id}/look", "Took a first look at a startup"), ("/lps", "Changed the investor list"), ("/import", "Imported a list of startups"), ("/fund", "Changed the fund settings"), ("/fund/learn", "Updated scoring from past decisions"), ("/flow", "Ran the full workflow"), ("/demo", "Turned the demo data on or off"),
           ("/digest", "Sent the daily email"), ("/tracxn/connect", "Started connecting Tracxn"), ("/tracxn/disconnect", "Disconnected Tracxn"), ("/agents/check", "Tested the agents"), ("/ask/web", "Searched the web"), ("/ask/watch", "Saved a search"),
           ("/scout", "Changed the scout's brief"), ("/scout/{id}", "Marked a lead"), ("/logout", "Signed out")]
app.add_middleware(Gate)  # added first, so it runs after the session is read
app.add_middleware(SessionMiddleware, secret_key=config.SECRET_KEY, same_site="strict", https_only=config.SECURE_COOKIES, max_age=7 * 86400)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
view = Jinja2Templates(directory=HERE / "templates")
PACK = packs.load(config.COUNTRY_PACK)
view.env.filters["money"] = PACK.money
MODEL = llm.from_env()
view.env.globals.update(model=MODEL.name if MODEL else None)
STATUS = {"contradicted": "Contradicted", "not_proven": "Not proven", "supported": "Matches founder's papers", "verified": "Verified"}
view.env.globals.update(STATUS=STATUS)
_failures = {}


@app.middleware("http")
async def safety(request, call_next):
    if request.method == "POST" and not request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if origin and origin != "null" and urlparse(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-site request refused"}, 403)
    response = await call_next(request)
    response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin", "X-Robots-Tag": "noindex, nofollow",
                             "Content-Security-Policy": "default-src 'self'; form-action 'self'; base-uri 'none'; style-src 'self'; script-src 'self'; frame-ancestors 'none'"})
    return response


def match_code(given):
    team = None
    for code, name in TEAMS.items():  # check every code so timing gives nothing away
        if secrets.compare_digest(code.encode(), (given or "").encode()):
            team = name
    return team


def slow_down(request):
    """At most 10 wrong codes per address in 10 minutes. Codes are long, so guessing from many addresses doesn't help either."""
    who = request.client.host if request.client else "?"
    if config.BEHIND_PROXY:  # otherwise everyone shares the host's own address, and one person's mistakes lock out all
        who = (request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "").split(",")[0]).strip()[:60] or who
    if len(_failures) > 5000:
        for k in [k for k, v in list(_failures.items()) if not v or v[-1] < time.time() - 600]:
            _failures.pop(k, None)
    recent = [t for t in _failures.get(who, []) if t > time.time() - 600]
    _failures[who] = recent
    if len(recent) >= 10:
        raise HTTPException(429, "Too many wrong codes. Wait 10 minutes.")
    return recent


def share_code(kind, code):
    """The secret part of a share link. It changes when the team's sign-in code changes, which switches old links off."""
    return urlsafe_b64encode(hmac.new(config.SECRET_KEY.encode(), f"share:{kind}:{code}".encode(), hashlib.sha256).digest())[:32].decode()


def share_links(request, team):
    https = config.SECURE_COOKIES or request.url.scheme == "https"
    home = f"{'https' if https else 'http'}://{request.headers.get('host', '')}/open/"
    return next(({kind: home + share_code(kind, code) for kind in ("look", "work")} | {"vcdaily": bridge.code(home.removesuffix("/open/"), share_code("vcdaily", code))} for code, name in TEAMS.items() if name == team), None)


LOOK = ("/queue", "/startups/", "/deals")  # what a "look only" link opens, besides the dashboard


class NeedLogin(Exception):
    pass


@app.exception_handler(NeedLogin)
async def _login(request, exc):
    return RedirectResponse("/login", 303)


def team_of(request):
    if request.url.path.startswith("/api/"):
        recent = slow_down(request)
        if request.url.path in ("/api/look", "/api/looks"):  # VC Daily's own key opens these two and nothing else
            given = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
            for code, name in TEAMS.items():
                if secrets.compare_digest(share_code("vcdaily", code).encode(), given.encode()):
                    return name
        team = match_code(request.headers.get("authorization", "").removeprefix("Bearer ").strip())
        if not team:
            recent.append(time.time())
            raise HTTPException(401, "Send your sign-in code as: Authorization: Bearer CODE")
        return team
    team = request.session.get("team")
    if team not in TEAMS.values():
        raise NeedLogin
    if request.session.get("look"):
        if request.method not in ("GET", "HEAD"):
            raise HTTPException(403, "This link is for looking only, so nothing was changed.")
        if request.url.path != "/" and not request.url.path.startswith(LOOK):
            raise HTTPException(403, "This page is for the team only.")
    return team


def page(request, name, status=200, **data):
    return view.TemplateResponse(request, name, data | {"public": config.PUBLIC, "temporary": config.TEMPORARY, "team": request.session.get("team"), "look": bool(request.session.get("look"))}, status_code=status)


UPLOADS = asyncio.Semaphore(1)  # files are held in memory while they are saved, so one upload at a time does that


def one_upload_at_a_time(page_function):
    @wraps(page_function)
    async def inner(*a, **k):
        async with UPLOADS:
            return await page_function(*a, **k)
    return inner


async def take(uploads, role, official=False):
    out = []
    if config.STORAGE_MB and any(u.filename for u in uploads or []) and await run_in_threadpool(store.stored_mb) >= config.STORAGE_MB:
        raise ingest.Unreadable("The storage is full. Download a backup, then delete old deals to make room.")
    for u in uploads or []:
        if not u.filename:
            continue
        data = await u.read(config.MAX_FILE_MB * 1024 * 1024 + 1)
        name = Path(u.filename.replace("\\", "/")).name
        if len(data) > config.MAX_FILE_MB * 1024 * 1024:
            raise ingest.Unreadable(f"{name} is larger than {config.MAX_FILE_MB} MB.")
        if Path(name).suffix.lower() not in ingest.ALLOWED:
            raise ingest.Unreadable(f"{name}: use PDF, PowerPoint, Word, Excel, CSV or text.")
        out.append({"name": name, "data": data, "role": role, "official": official})
    return out


def work_out(given):
    def amount(key):
        raw = given.get(key, "").strip()
        found = PACK.find_money(raw if any(ch.isalpha() or ch == "₹" for ch in raw) else "₹" + raw)
        if not found:
            raise ValueError(f"Write {key.replace('_', ' ')} as an amount, for example 2 crore.")
        return found[0][0]
    try:
        return returns.model(amount("cheque"), amount("post_money"), float(given.get("years") or 6), float(given.get("dilution") or 45),
                             {"Bear": amount("bear"), "Base": amount("base"), "Bull": amount("bull")}), None
    except ValueError as exc:
        text = str(exc)
        return None, "Years and dilution must be plain numbers." if "could not convert" in text else text


EXTRAS = {"sells": 160, "call_notes": 12000}
FIELDS = [key for site in PACK.LOOKUPS for key, _, _ in site["fields"]]


@app.get("/health")
def health(deep: int = 0):
    """The host calls this every few seconds, so it stays light. /health?deep=1 also asks the database."""
    slowest = max((time.monotonic() - t for t in worker.alive.values()), default=None)
    limit = 15 * 60 + config.IDLE_SECONDS
    out = {"ok": not config.WORKERS or slowest is None or slowest < limit}
    if deep:
        try:
            out["database"] = store.ping()
            out["kept"] = not config.TEMPORARY
            n, minutes = store.waiting()
            out |= {"waiting": n, "oldest_minutes": minutes, "worker": out["ok"]}
            out["ok"] = out["ok"] and out["database"] and minutes < 60
        except Exception:
            logging.getLogger("dealproof").exception("health")
            out |= {"ok": False, "database": False}
    return JSONResponse(out, 200 if out["ok"] else 503)


_one_backup = threading.Lock()


@app.get("/backup.zip")
def download_backup(request: Request):
    """Everything the team has stored, in one file. Built on disk, so it needs little memory."""
    team = team_of(request)
    if not _one_backup.acquire(blocking=False):
        raise HTTPException(429, "A backup is already being made. Try again in a minute.")
    try:
        path = backup.make(team)
        store.record(team, request.session.get("who") or "Team", "Downloaded a full backup")
    finally:
        _one_backup.release()
    return FileResponse(path, filename=f"dealproof-backup-{date.today()}.zip", media_type="application/zip", background=BackgroundTask(path.unlink, missing_ok=True))


@app.get("/activity", response_class=HTMLResponse)
def activity(request: Request):
    return page(request, "activity.html", events=store.list_events(team_of(request)))


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if request.session.get("team") in TEAMS.values():
        return RedirectResponse("/", 303)
    return page(request, "login.html")


@app.post("/login")
def login(request: Request, code: str = Form(""), who: str = Form("")):
    recent = slow_down(request)
    team = match_code(code.strip())
    if not team:
        recent.append(time.time())
        return page(request, "login.html", 401, error="That code isn't right. Check it and try again.")
    request.session.clear()
    request.session["team"], request.session["who"] = team, " ".join(who.split())[:60] or "Team"
    store.record(team, request.session["who"], "Signed in")
    return RedirectResponse("/", 303)


@app.get("/open/{token}", response_class=HTMLResponse)
def open_link(request: Request, token: str):
    """A share link: one click, no code to type. The page then moves on by itself, as strict cookies need a step inside the site."""
    recent, found = slow_down(request), None
    for code, name in TEAMS.items():
        for kind in ("look", "work"):
            if secrets.compare_digest(share_code(kind, code).encode(), token.encode()):
                found = (name, kind)
    if not found:
        recent.append(time.time())
        return page(request, "login.html", 403, error="This link doesn't work any more. Ask the team for the new one.")
    request.session.clear()
    request.session["team"] = found[0]
    if found[1] == "look":
        request.session["look"] = 1
    request.session["who"] = "Guest link" if found[1] == "look" else "Team link"
    store.record(found[0], request.session["who"], "Opened the site")
    return page(request, "open.html")


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/" if config.PUBLIC else "/login", 303)


@app.get("/deals", response_class=HTMLResponse)
def deals_page(request: Request, p: int = 1, q: str = ""):
    p = max(p, 1)
    deals, total = store.list_deals(team_of(request), p, 50, q[:100])
    waiting = any(d.status in ("queued", "running") for d in deals)
    return page(request, "home.html", deals=deals, total=total, p=p, q=q, more=total > p * 50, waiting=waiting)


@app.post("/deals")
@one_upload_at_a_time
async def create(request: Request, name: str = Form(""), deck: list[UploadFile] = File(...),
                 documents: list[UploadFile] = File(None), official: list[UploadFile] = File(None)):
    team = team_of(request)
    try:
        decks = await take(deck, "deck")
        if not decks:
            raise ingest.Unreadable("Choose a pitch deck first.")
        docs = await take(documents, "document") + await take(official, "document", True)
        if len(decks) > 1:
            if docs:
                raise ingest.Unreadable("Add supporting documents to one deal at a time. For several decks, upload the decks alone.")
            for d in decks:
                await run_in_threadpool(store.add_deal, team, Path(d["name"]).stem, [d])
            return RedirectResponse("/deals", 303)
        deal_id = await run_in_threadpool(store.add_deal, team, name.strip() or Path(decks[0]["name"]).stem, decks + docs)
        return RedirectResponse(f"/deals/{deal_id}", 303)
    except ingest.Unreadable as exc:
        deals, total = store.list_deals(team)
        return page(request, "home.html", 400, deals=deals, total=total, p=1, q="", more=total > 50, waiting=False, error=str(exc))


def load(request, deal_id):
    deal, report, files = store.get_deal(team_of(request), deal_id)
    if not deal:
        raise HTTPException(404, "No such deal in your workspace")
    return deal, report, files


@app.get("/deals/{deal_id}", response_class=HTMLResponse)
def show(request: Request, deal_id: str):
    deal, report, files = load(request, deal_id)
    given = dict(request.query_params)
    payback = problem = None
    if given.get("cheque"):
        payback, problem = work_out(given)
    return page(request, "deal.html", deal=deal, r=report, files=files, lookups=json.loads(deal.lookups), sites=PACK.LOOKUPS,
                waiting=deal.status in ("queued", "running"), given=given, payback=payback, payback_problem=problem, search_on=market.enabled(),
                own=store.portfolio(team_of(request), deal_id)[0])


@app.post("/deals/{deal_id}/evidence")
@one_upload_at_a_time
async def evidence(request: Request, deal_id: str, documents: list[UploadFile] = File(None), official: list[UploadFile] = File(None),
                   termsheet: list[UploadFile] = File(None)):
    deal, report, files = load(request, deal_id)
    form = await request.form()
    lookups = {k: str(form.get(k) or "").strip()[:EXTRAS.get(k, 300)] for k in [*FIELDS, *EXTRAS] if k in form}
    try:
        new = await take(documents, "document") + await take(official, "document", True) + await take(termsheet, "termsheet")
    except ingest.Unreadable as exc:
        return page(request, "deal.html", 400, deal=deal, r=report, files=files, lookups=lookups, sites=PACK.LOOKUPS, waiting=False, error=str(exc), given={}, search_on=market.enabled(), own={"money": None, "updates": []})
    await run_in_threadpool(store.add_to_deal, team_of(request), deal_id, new, lookups)
    return RedirectResponse(f"/deals/{deal_id}", 303)


@app.post("/deals/{deal_id}/decision")
def decision(request: Request, deal_id: str, decision: str = Form(""), note: str = Form("")):
    if decision not in ("passed", "tracking", "invested", ""):
        raise HTTPException(400, "Unknown decision")
    if not store.decide(team_of(request), deal_id, decision, note.strip()[:4000]):
        raise HTTPException(404)
    return RedirectResponse(f"/deals/{deal_id}#decision", 303)


@app.post("/deals/{deal_id}/delete")
def remove(request: Request, deal_id: str):
    store.delete(team_of(request), deal_id)
    return RedirectResponse("/deals", 303)


def rupees(raw, label, blank=None):
    raw = (raw or "").strip()
    if not raw:
        if blank is not None:
            return blank
        raise HTTPException(400, f"Fill in: {label}")
    found = PACK.find_money(raw if any(ch.isalpha() or ch == "₹" for ch in raw) else "₹" + raw)
    if not found or found[0][1] != "INR":
        raise HTTPException(400, f"Write {label} in rupees, for example 2 crore.")
    return found[0][0]


@app.post("/deals/{deal_id}/holding")
def holding(request: Request, deal_id: str, cost: str = Form(""), when: str = Form(""), value: str = Form(""), basis: str = Form(""), returned: str = Form("")):
    team = team_of(request)
    try:
        day = date.fromisoformat(when)
    except ValueError as exc:
        raise HTTPException(400, "Choose the date you invested.") from exc
    paid = rupees(cost, "amount invested")
    if paid <= 0 or day > date.today():
        raise HTTPException(400, "The amount must be above zero and the date can't be in the future.")
    if not store.save_holding(team, deal_id, cost=paid, date=day.isoformat(), value=rupees(value, "current value", paid),
                              value_basis=basis.strip()[:200] or "Held at cost", returned=rupees(returned, "money returned", 0.0)):
        raise HTTPException(404)
    return RedirectResponse(f"/deals/{deal_id}#investment", 303)


@app.post("/deals/{deal_id}/update")
def company_update(request: Request, deal_id: str, month: str = Form(""), pasted: str = Form(""), note: str = Form(""), revenue: str = Form(""),
                   cash: str = Form(""), burn: str = Form(""), customers: str = Form(""), employees: str = Form("")):
    team = team_of(request)
    if not re.fullmatch(r"20\d\d-(?:0[1-9]|1[0-2])", month):
        raise HTTPException(400, "Choose the month this update covers.")
    numbers = fund.from_text(pasted[:20000], PACK) if pasted.strip() else {}
    for key, raw in (("revenue", revenue), ("cash", cash), ("burn", burn)):
        if raw.strip():
            numbers[key] = rupees(raw, key)
    for key, raw in (("customers", customers), ("employees", employees)):
        if raw.strip():
            if not re.fullmatch(r"[\d,]+", raw.strip()):
                raise HTTPException(400, f"Write {key} as a plain number.")
            numbers[key] = float(raw.replace(",", ""))
    if not numbers:
        raise HTTPException(400, "No numbers were found. Fill in at least one box.")
    if not store.save_update(team, deal_id, month, numbers, note.strip()[:2000]):
        raise HTTPException(404)
    return RedirectResponse(f"/deals/{deal_id}#investment", 303)


def companies(team):
    rows = store.portfolio(team)
    for r in rows:
        r["alerts"], r["runway"] = fund.alerts(r["updates"]), fund.runway(r["updates"][0]) if r["updates"] else None
    held = [r["money"] | {"date": date.fromisoformat(r["money"]["date"])} for r in rows if r["money"]]
    return rows, fund.summary(held) if held else None


@app.get("/portfolio", response_class=HTMLResponse)
def portfolio_page(request: Request):
    rows, total = companies(team_of(request))
    return page(request, "portfolio.html", rows=rows, total=total, today=date.today())


@app.exception_handler(HTTPException)
async def friendly_error(request, exc):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": exc.detail}, exc.status_code)
    return page(request, "problem.html", exc.status_code, message=exc.detail if exc.status_code != 404 else "That page doesn't exist in your workspace.")


@app.get("/scout", response_class=HTMLResponse)
def scout_page(request: Request, show: str = "new"):
    team, show = team_of(request), show if show in ("new", "saved") else "new"
    return page(request, "scout.html", t=store.get_thesis(team), leads=store.list_leads(team, show), show=show)


@app.post("/scout")
def scout_save(request: Request, want: str = Form(""), avoid: str = Form("")):
    store.set_thesis(team_of(request), want.strip()[:1000], avoid.strip()[:1000])
    return RedirectResponse("/scout", 303)


@app.post("/scout/{lead_id}")
def scout_mark(request: Request, lead_id: str, status: str = Form(...)):
    if status not in ("saved", "hidden", "new"):
        raise HTTPException(400)
    store.mark_lead(team_of(request), lead_id, status)
    return RedirectResponse("/scout", 303)


# ------------------------------------------------------------------- API
@app.post("/api/deals")
@one_upload_at_a_time
async def api_create(request: Request, name: str = Form(""), deck: UploadFile = File(...), documents: list[UploadFile] = File(None),
                     official: list[UploadFile] = File(None), lookups: str = Form("{}")):
    team = team_of(request)
    try:
        extra = json.loads(lookups)
        extra = {k: str(v)[:EXTRAS.get(k, 300)] for k, v in extra.items() if k in FIELDS or k in EXTRAS}
        files = await take([deck], "deck") + await take(documents, "document") + await take(official, "document", True)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"id": await run_in_threadpool(store.add_deal, team, name.strip() or Path(deck.filename or "deck").stem, files, extra), "status": "queued"}


def tell(team, startup):
    wrote, decisions, headlines = store.progress(team)
    return bridge.answer(startup, wrote, decisions, headlines.get(startup.get("deal_id"), ""))


@app.post("/api/look")
def api_look(request: Request, startup: dict = Body(...)):
    """VC Daily asks about one startup and gets the verdict in the same answer."""
    team, item = team_of(request), bridge.tidy(startup)
    if not item.get("name"):
        raise HTTPException(400, "Send the startup's name.")
    store.save_startups(team, [item], bridge.SOURCE)
    key = sourcing.key_of(item["name"])
    row = next(s for s in store.list_startups(team) if sourcing.key_of(s["name"]) == key)
    if not market.enabled():
        raise HTTPException(503, "DealProof has no web search key yet.")
    try:
        bridge.look(team, row["id"], again=bool(startup.get("again")))
    except bridge.Busy as exc:
        raise HTTPException(429, str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(503, "The search service didn't answer. Try again in a few minutes.") from exc
    return tell(team, store.get_startup(team, row["id"])) | {"id": row["id"]}


@app.get("/api/looks")
def api_looks(request: Request):
    """Where every startup stands, for VC Daily's morning run."""
    team = team_of(request)
    wrote, decisions, headlines = store.progress(team)
    rows = [bridge.answer(s, wrote, decisions, headlines.get(s.get("deal_id"), "")) for s in store.list_startups(team) if not s["demo"]]
    return {"startups": [{k: r[k] for k in ("name", "stage", "view", "why", "at")} for r in rows if r["view"]][:500]}


@app.get("/api/deals/{deal_id}")
def api_get(request: Request, deal_id: str):
    deal, report, _ = load(request, deal_id)
    return {"id": deal.id, "name": deal.name, "status": deal.status, "stage": deal.stage, "error": deal.error, "report": report if deal.status == "done" else None}


for _code, _name in TEAMS.items():
    if len(_code) < 12:
        logging.getLogger("dealproof").warning("The sign-in code of team %s is short. Use at least 12 characters that nobody can guess.", _name)
desk.setup(app, page, team_of, rupees, MODEL, share_links)


def main():
    import uvicorn
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host=config.env("HOST", "127.0.0.1"), port=int(config.env("PORT", "8000")), log_level="info")


if __name__ == "__main__":
    main()
