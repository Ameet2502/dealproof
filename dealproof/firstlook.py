"""First look: judges a startup that has no deck yet, from public pages only.

It answers one question: is this worth a first call? It never says "invest", because
public pages can't show whether revenue, loans or shareholding are what the founders say.
Every line carries the words and the address it came from."""
import re
import time
from datetime import datetime, timedelta, timezone

import httpx

from . import market, packs, rank
from .config import COUNTRY_PACK, env
from .extract import squash
from .founders import PRIVATE, sentences

PER_DAY = int(env("LOOKS_PER_DAY", "30"))  # three web searches each
FRESH_DAYS = 14
SEARCH_SECONDS = 35  # VC Daily waits a minute for the answer
CALL, WATCH, CARE, UNFIT, LITTLE = "Worth a first call", "Watch", "Look closer first", "Not a fit for you", "Too little is public"
RAISED = re.compile(r"\b(?:rais(?:es|ed|ing)|secur(?:es|ed)|bag(?:s|ged)|clos(?:es|ed)|land(?:s|ed)|funding|round|backed|invest(?:ed|s|ment))\b", re.I)
SELLS = re.compile(r"\b(?:customers?|clients?|users?|merchants?|revenue|ARR|GMV|orders?|profitable|contracts?|pilots?)\b", re.I)
COUNTED = re.compile(r"\d[\d,.]*\s*(?:\+|k|m|mn|million|lakh|crore)?\+?\s+(?:[a-z-]+\s+){0,2}(?:customers|clients|users|merchants|teams|projects|installations|stores|lenders|subscribers|downloads|orders|farmers|schools|hospitals|law firms|businesses)\b", re.I)
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
FOLLOWS = re.compile(r"^(?:It|Its|The (?:startup|start-up|company|firm|platform|app|brand|lender|fintech)|They)\b")
FOUNDED = re.compile(r"\b(?:[Cc]o-?)?[Ff]ounded(?: in \d{4})? by (?:brothers |sisters |friends )?((?:[A-Z][\w.'’-]+(?:\s+[A-Z][\w.'’-]+){0,3}(?:,\s*|\s+and\s+|\s*&\s*)?){1,5})|\bfounders?,? ([A-Z][\w.'’-]+\s+[A-Z][\w.'’-]+)")
TROUBLE = re.compile(r"\b(?:lawsuits?|sued|sues|arrest(?:ed|s)?|charge ?sheet|insolvency|bankrupt(?:cy)?|nclt|layoffs?|lays? off|laid off|shut(?:s|ting)? down|shuts|ceased operations|fined|penalty|raided|defaulted|"
                     r"whistleblower|misreport\w*|(?:alleg|accus)\w+|(?:fraud|forgery|cheating) (?:case|charges?|probe|allegations?)|under (?:investigation|scrutiny)|investigat(?:ed|ing)|investigation (?:into|against|over|alleging)|swept up in|(?:suspend(?:s|ed)|halt(?:s|ed)|stop(?:s|ped)) (?:all |its )?(?:services?|operations)|collaps(?:e|ed|es)|jobless|(?:unpaid|delayed) (?:salar\w+|wages)|misappropriat\w+|siphon\w*|diver(?:ted|sion of) funds|forensic audit|winding up|liquidation|data breach|hacked)\b", re.I)
BEFORE_MONEY = ["The pitch deck", "Two years of filed accounts and the last 3 bank statements", "The shareholder list (cap table) with every loan and note", "Calls with 3 paying customers", "A signed paper that gives the company its IP"]


# "helps workers with delayed salaries" is what a startup sells, not what happened to it
SOLVES = re.compile(rf"\b(?:helps?|offers?|provides?|detects?|prevents?|fights?|solves?|insures?|protects?|tracks?|builds?|sells?|platform for|tools? (?:for|to))\b[^,;.]{{0,80}}?(?:{TROUBLE.pattern})", re.I)


def _site(url):
    return re.sub(r"^www\.", "", httpx.URL(url).host)


def _names(s):
    return [x.strip() for x in re.split(r",|;|\band\b|&", " , ".join(str(s.get(k) or "") for k in ("founders", "investors"))) if len(x.strip()) > 3]


def _met(person, line):
    """A founder counts as named when first name and surname are both there, as in "Asha and Vikram Rao"."""
    parts = re.findall(r"[\w'’-]+", person)
    return bool(parts) and all(re.search(rf"(?<!\w){re.escape(x)}(?!\w)", line, re.I) for x in (parts[0], parts[-1]))


def _own_domain(name, pages):
    """The startup's own address, when a page prints it, such as "payneer.in"."""
    key = re.sub(r"\W", "", name.lower())
    for p in pages:
        m = re.search(rf"(?<![\w@.-])(?:https?://)?(?:www\.)?({re.escape(key)}\.(?:com|in|co\.in|ai|io|co|app|tech|org|net|money|finance|health|bio))(?![\w-]|\.\w)", f"{p['title']} {p['text']}", re.I)
        if m:
            return m[1].lower(), p
    return None


def about_them(page, s):
    """The page must name the startup and something else we know about it. Short names belong to many companies."""
    text = f"{page['title']} {page['text']}"
    if not re.search(rf"(?<!\w){re.escape(s['name'])}(?!\w)", text, re.I if len(s["name"]) > 7 else 0):
        return False
    body, host = squash(text), re.sub(r"\W", "", _site(page["url"]).split(".")[0])
    if re.sub(r"\W", "", s["name"].lower()) == host or (s.get("website") and _site(page["url"]) in str(s["website"])):
        return True
    known = _names(s) + [s.get("city") or "", s.get("subsector") or ""]
    words = {w for w in re.findall(r"[a-z]{5,}", (s.get("about") or "").lower())} - {"startup", "company", "platform", "based", "helps", "offers", "their", "which", "founded", "raised", "funding", "business", "technology"}
    return any(len(k) > 2 and squash(k) in body for k in known) or sum(w in body for w in words) >= min(2, max(1, len(words)))


def take(s, profile=None, client=None, today=None):
    """Look at one startup. Raises httpx errors when no search service answers."""
    name, pack = s["name"], packs.load(COUNTRY_PACK)
    client = client or httpx.Client(timeout=30)
    hint = " ".join(x for x in (s.get("subsector") or s.get("sector") or "", s.get("city") or s.get("country") or "") if x and x != "Other")
    pages, seen, ignored, begin, asked = [], set(), 0, time.monotonic(), 0
    for q in (f'"{name}" {hint} startup funding round investors', f'"{name}" {hint} lawsuit OR layoffs OR fraud OR complaint', f'"{name}" {hint} founders customers revenue'):
        if time.monotonic() - begin > SEARCH_SECONDS:
            break  # a slow search service. What was found so far still counts
        try:
            found = market.search(q, client)
        except httpx.HTTPError:
            if not asked:
                raise
            break  # it stopped halfway, for example because the credit ran out
        asked += 1
        for p in found:
            if p["url"] in seen:
                continue
            seen.add(p["url"])
            if about_them(p, s):
                pages.append(p)
            else:
                ignored += 1
    lines = [(x, p) for p in pages for x in sentences(f"{p['title']}. {p['text']}") if not PRIVATE.search(x)]
    ours = [(x, p) for x, p in lines if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", x, re.I)]
    for p in pages:  # "It has 200,000 customers" after a sentence that names the startup is about the startup
        mine = [x for x, q in lines if q is p]
        ours += [(b, p) for a, b in zip(mine, mine[1:]) if FOLLOWS.match(b) and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", a, re.I) and (b, p) not in ours]
    checks = []

    def add(what, state, said, line=None):
        checks.append({"what": what, "state": state, "said": said, "quote": line[0][:300] if line else "", "url": line[1]["url"] if line else "", "site": _site(line[1]["url"]) if line else ""})

    sites = {_site(p["url"]) for p in pages}
    key = re.sub(r"\W", "", name.lower())
    own = next((p for p in pages if re.sub(r"\W", "", _site(p["url"]).split(".")[0]) == key or (s.get("website") and _site(p["url"]) in str(s["website"]))), None)
    printed_at = None if own else _own_domain(name, pages)
    add("Website", "good" if own or s.get("website") or printed_at else "missing", f"A page gives its address: {printed_at[0]}." if printed_at and not s.get("website") else "It has its own site." if own or s.get("website") else "Its own site didn't come up.", (own["title"], own) if own else None)

    rounds = [(x, p) for x, p in ours if RAISED.search(x) and pack.find_money(x)]
    where = {_site(p["url"]) for _, p in rounds}
    add("Funding round", "good" if len(where) > 1 else "warn" if where else "missing",
        f"{len(where)} separate sites report a round. They may all repeat one press release." if len(where) > 1 else "Only one site reports the round." if where else "No page with an amount was found.", rounds[0] if rounds else None)
    amounts = {}
    for x, _ in rounds:
        value, currency, printed, _ = pack.find_money(x)[0]
        amounts.setdefault(currency, {})[value] = printed
    apart = next((v for v in amounts.values() if len(v) > 1 and max(v) > 1.25 * min(v)), None)
    if apart:
        add("Amounts", "warn", f"The pages give different amounts: {apart[min(apart)]} and {apart[max(apart)]}. It may be two rounds. Ask which is right.")

    people = [n for n in re.split(r",|\band\b|&", str(s.get("founders") or "")) if len(n.strip()) > 3]
    if not people:  # nobody told us, so take the names from a sentence about this startup
        for x, p in ours:
            m = FOUNDED.search(x)
            if m:
                people = [n.strip(" ,.") for n in re.split(r",|\band\b|&", m[1] or m[2]) if len(n.strip(" ,.").split()) > 1]
                break
    met = [n.strip() for n in people if any(_met(n, x) for x, _ in lines)]
    add("Founders", "good" if met else "missing", f"Named in public: {', '.join(met)}." if met else "No founder could be confirmed by name.", next(((x, p) for x, p in lines if met and _met(met[0], x)), None))

    sells = next(((x, p) for x, p in lines if (x, p) in ours and SELLS.search(x) and re.search(r"\d", YEAR.sub("", x)) and not RAISED.search(x)), None) or next(((x, p) for x, p in ours if COUNTED.search(x)), None)
    add("Customers or revenue", "claim" if sells else "missing", "They say this in public. Nobody has checked it." if sells else "No figure for customers or revenue is public.", sells)

    bad = [(x, p) for x, p in ours if TROUBLE.search(x) and not SOLVES.search(x)]
    for line in bad[:3]:
        add("Trouble", "warn", "A public page mentions this. It is a mention, not a finding. Read it and ask the founder.", line)

    suits, fits = rank.fit(s, {"profile": profile or {}})
    if suits is not None:
        add("Fit with your fund", "good" if suits >= 70 else "warn" if suits < 45 else "claim", fits[0].upper() + fits[1:] + ".")

    good = {c["what"] for c in checks if c["state"] == "good"}
    if asked < 2:  # the search for trouble is the second one. Silence means nothing when nobody asked
        add("Trouble", "missing", "The search for trouble didn't finish, so nothing is known about it.")
    if not pages:
        verdict, why = LITTLE, "No page could be tied to this startup, so there is nothing to judge."
    elif bad:
        verdict, why = CARE, "A public page mentions possible trouble. Clear that up before anything else."
    elif suits is not None and suits < 45:
        verdict, why = UNFIT, f"It doesn't match what you look for: {fits}."
    elif asked < 2:
        verdict, why = WATCH, "The web search stopped before it could look for trouble. Check it again later."
    elif "Founders" in good and ("Funding round" in good or sells or "Website" in good and rounds):
        verdict, why = CALL, "The founders and " + ("the round" if rounds else "some customers") + " are public, and no trouble came up."
    else:
        verdict, why = WATCH, "Too much is unconfirmed: " + ", ".join(c["what"].lower() for c in checks if c["state"] == "missing") + "."
    ask = [x for x in ("Which amount is right, and was it one round or two?" if apart else "", "What happened here, and is it settled? " + bad[0][1]["url"] if bad else "", "Who are the founders, and what share does each hold?" if not met else "",
                       "How many customers pay today, and how much a month?" if not sells else "Can we see the billing list behind the public customer or revenue figure?") if x]
    return {"verdict": verdict, "why": why, "checks": checks, "ask": ask, "needed": BEFORE_MONEY, "pages": len(pages), "sites": len(sites), "ignored": ignored, "partial": asked < 2, "at": (today or datetime.now(timezone.utc)).isoformat(timespec="seconds")}


def is_fresh(look, days=FRESH_DAYS, today=None):
    if look.get("partial"):
        return False
    try:
        return (today or datetime.now(timezone.utc)) - datetime.fromisoformat(look["at"]) < timedelta(days=days)
    except (KeyError, TypeError, ValueError):
        return False
