"""The link between VC Daily (which finds startups) and DealProof (which checks them).

VC Daily sends a startup and gets the verdict back. DealProof can also fetch VC Daily's public list.
The two share one connection code that opens nothing else in DealProof."""
import base64
import json
import re
import threading
from collections import defaultdict
from datetime import date

import httpx

from . import firstlook, sectors, store
from .config import env

SOURCE = "VC Daily"
HOME = "https://script.google.com/macros/s/AKfycby_lNBgDndoo0LohmQu2ggCD2nK6kE0kh1bK8Dsw8Eyc-CaLOSf580-038FlX3S95mn/exec"
URL = env("VC_DAILY_URL", HOME)
ENV_OFF = env("VC_DAILY") == "0"


def code(address, token):
    """One line to paste into VC Daily: where DealProof is, and the key to the first-look door."""
    return base64.urlsafe_b64encode(f"{address.rstrip('/')}|{token}".encode()).decode().rstrip("=")


def tidy(row):
    """A startup as VC Daily describes it, in DealProof's words. Unknown fields are left out."""
    text = lambda *names: next((re.sub(r"\s+", " ", str(row[n])).strip()[:300] for n in names if row.get(n) not in (None, "")), "")
    name = text("Company Name", "name")[:120]
    about, sector, sub = text("Overview", "about"), text("Sector", "sector"), text("Subsector", "subsector")
    if not sectors.exists(sector, sub):
        sector, sub = sectors.classify(about, about)
    out = {"name": name, "about": about, "sector": sector or "Other", "subsector": sub, "city": text("City", "city"), "country": text("Country", "country"), "founders": text("Founders", "founders"),
           "stage": text("Company Stage", "stage"), "round_text": text("Latest Round Amount", "amount"), "website": text("Website", "website"), "news_url": text("Source", "url"),
           "investors": ", ".join(dict.fromkeys(x.strip() for x in f"{text('Investors', 'investors')},{text('Lead Investor', 'lead')}".replace(" and ", ",").split(",") if x.strip()))}
    out["last_round_date"] = text("Date", "date")[:10] if out["round_text"] else ""
    out["website"] = out["website"] if out["website"].startswith(("http://", "https://")) else ""
    out["news_url"] = out["news_url"] if out["news_url"].startswith(("http://", "https://")) else ""
    return {k: v for k, v in out.items() if v}


def pull(team, client=None):
    """Bring in VC Daily's public list. Returns (added, updated)."""
    client = client or httpx.Client(timeout=60, follow_redirects=True)
    r = client.post(URL, content=json.dumps({"do": "board"}), headers={"Content-Type": "text/plain"})
    r.raise_for_status()
    try:
        rows = r.json()["startups"]
        items = [tidy(x) for x in rows if isinstance(x, dict)]
    except (ValueError, KeyError, TypeError) as exc:
        raise httpx.HTTPError("VC Daily's list is closed or unreadable") from exc
    items = [x | {"open": dict(x)} for x in items if x.get("name")]  # "open" is what VC Daily itself shows to everyone
    done = store.save_startups(team, items, SOURCE)
    store.close_others(team, [x["name"] for x in items])  # a startup taken off VC Daily's page leaves the open page too
    return done


_looking = defaultdict(threading.Lock)  # one look at a time for each startup


def look(team, startup_id, client=None, again=False):
    """First look at one startup. When VC Daily gives up waiting and asks again, the second call gets the first one's answer."""
    if len(_looking) > 2000:
        _looking.clear()
    lock = _looking[(team, startup_id)]
    waited = lock.locked()
    with lock:
        return _look(team, startup_id, client, again and not waited)


def _look(team, startup_id, client, again):
    """First look at one startup, kept with it. A recent one is reused."""
    s = store.get_startup(team, startup_id)
    if not s:
        return None
    old = s.get("look") or {}
    if not again and firstlook.is_fresh(old):
        return old
    if not store.spend(team, "looks", date.today().isoformat(), firstlook.PER_DAY):
        raise Busy(f"Today's {firstlook.PER_DAY} first looks are used. Try again tomorrow.")
    got = firstlook.take(s, store.get_profile(team), client or httpx.Client(timeout=12))
    store.save_startups(team, [{"name": s["name"], "look": got}], SOURCE if SOURCE in s["source"] else s["source"].split(",")[0])
    return got


class Busy(Exception):
    pass


STAGES = ("Found", "First look", "Contacted", "Deck checked", "Decided")


def stage(s, contacted=(), decisions=None):
    """How far a startup has come."""
    if (decisions or {}).get(s.get("deal_id")) or s.get("status") == "passed":
        return "Decided"
    return "Deck checked" if s.get("deal_id") else "Contacted" if s["id"] in contacted else "First look" if s.get("look") else "Found"


def answer(s, contacted=(), decisions=None, headline=""):
    """What VC Daily is told about a startup."""
    got, at = s.get("look") or {}, stage(s, contacted, decisions)
    view = got.get("verdict", "")
    if at == "Deck checked":
        view = "Deck checked: " + (headline or "in progress")
    elif at == "Decided":
        view = {"passed": "Passed", "tracking": "Tracking", "invested": "Invested"}.get((decisions or {}).get(s.get("deal_id")) or "passed")
    return {"name": s["name"], "stage": at, "view": view, "why": got.get("why", ""), "ask": got.get("ask", []), "needed": got.get("needed", []), "at": got.get("at", ""),
            "checks": [{k: c[k] for k in ("what", "state", "said", "url")} for c in got.get("checks", [])]}
