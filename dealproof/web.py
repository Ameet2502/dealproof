"""The website and the API."""
import json
import logging
import re
import secrets
import time
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import config, desk, fund, ingest, llm, market, packs, returns, store, worker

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
    response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
                             "Content-Security-Policy": "default-src 'self'; form-action 'self'; base-uri 'none'; style-src 'self'; script-src 'self'; frame-ancestors 'none'"})
    return response


def match_code(given):
    team = None
    for code, name in TEAMS.items():  # check every code so timing gives nothing away
        if secrets.compare_digest(code.encode(), (given or "").encode()):
            team = name
    return team


def slow_down(request):
    """At most 10 wrong codes per address in 10 minutes."""
    who = request.client.host if request.client else "?"
    recent = [t for t in _failures.get(who, []) if t > time.time() - 600]
    _failures[who] = recent
    if len(recent) >= 10:
        raise HTTPException(429, "Too many wrong codes. Wait 10 minutes.")
    return recent


class NeedLogin(Exception):
    pass


@app.exception_handler(NeedLogin)
async def _login(request, exc):
    return RedirectResponse("/login", 303)


def team_of(request):
    if request.url.path.startswith("/api/"):
        recent = slow_down(request)
        team = match_code(request.headers.get("authorization", "").removeprefix("Bearer ").strip())
        if not team:
            recent.append(time.time())
            raise HTTPException(401, "Send your sign-in code as: Authorization: Bearer CODE")
        return team
    team = request.session.get("team")
    if team not in TEAMS.values():
        raise NeedLogin
    return team


def page(request, name, status=200, **data):
    return view.TemplateResponse(request, name, data | {"team": request.session.get("team")}, status_code=status)


async def take(uploads, role, official=False):
    out = []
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
def health():
    return {"ok": True}


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return page(request, "login.html")


@app.post("/login")
def login(request: Request, code: str = Form("")):
    recent = slow_down(request)
    team = match_code(code.strip())
    if not team:
        recent.append(time.time())
        return page(request, "login.html", 401, error="That code isn't right. Check it and try again.")
    request.session.clear()
    request.session["team"] = team
    return RedirectResponse("/", 303)


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", 303)


@app.get("/deals", response_class=HTMLResponse)
def deals_page(request: Request, p: int = 1, q: str = ""):
    p = max(p, 1)
    deals, total = store.list_deals(team_of(request), p, 50, q[:100])
    waiting = any(d.status in ("queued", "running") for d in deals)
    return page(request, "home.html", deals=deals, total=total, p=p, q=q, more=total > p * 50, waiting=waiting)


@app.post("/deals")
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
                store.add_deal(team, Path(d["name"]).stem, [d])
            return RedirectResponse("/deals", 303)
        deal_id = store.add_deal(team, name.strip() or Path(decks[0]["name"]).stem, decks + docs)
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
async def evidence(request: Request, deal_id: str, documents: list[UploadFile] = File(None), official: list[UploadFile] = File(None),
                   termsheet: list[UploadFile] = File(None)):
    deal, report, files = load(request, deal_id)
    form = await request.form()
    lookups = {k: str(form.get(k) or "").strip()[:EXTRAS.get(k, 300)] for k in [*FIELDS, *EXTRAS] if k in form}
    try:
        new = await take(documents, "document") + await take(official, "document", True) + await take(termsheet, "termsheet")
    except ingest.Unreadable as exc:
        return page(request, "deal.html", 400, deal=deal, r=report, files=files, lookups=lookups, sites=PACK.LOOKUPS, waiting=False, error=str(exc), given={}, search_on=market.enabled(), own={"money": None, "updates": []})
    store.add_to_deal(team_of(request), deal_id, new, lookups)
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
async def api_create(request: Request, name: str = Form(""), deck: UploadFile = File(...), documents: list[UploadFile] = File(None),
                     official: list[UploadFile] = File(None), lookups: str = Form("{}")):
    team = team_of(request)
    try:
        extra = json.loads(lookups)
        extra = {k: str(v)[:EXTRAS.get(k, 300)] for k, v in extra.items() if k in FIELDS or k in EXTRAS}
        files = await take([deck], "deck") + await take(documents, "document") + await take(official, "document", True)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"id": store.add_deal(team, name.strip() or Path(deck.filename or "deck").stem, files, extra), "status": "queued"}


@app.get("/api/deals/{deal_id}")
def api_get(request: Request, deal_id: str):
    deal, report, _ = load(request, deal_id)
    return {"id": deal.id, "name": deal.name, "status": deal.status, "stage": deal.stage, "error": deal.error, "report": report if deal.status == "done" else None}


desk.setup(app, page, team_of, rupees, MODEL)


def main():
    import uvicorn
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host=config.env("HOST", "127.0.0.1"), port=int(config.env("PORT", "8000")), log_level="info")


if __name__ == "__main__":
    main()
