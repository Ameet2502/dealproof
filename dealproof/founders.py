"""Founder check: compares what a founder says about their work with public sources.

Kept narrow on purpose. It covers professional history only, for a founder you are
already talking to, and it needs you to confirm they know. It never looks for home,
family, health, religion, politics or social life. Checks delete themselves."""
import re

import httpx

from . import market
from .config import env
from .extract import squash
from .llm import LLMError

KEEP_DAYS = int(env("FOUNDER_CHECK_DAYS", "180"))
PRIVATE = re.compile(r"\b(?:wife|husband|married|marriage|divorc\w*|son|daughter|children|parents|father|mother|family|residen(?:t|ce|tial)|lives in|home address|flat no|phone|mobile"
                     r"|religio\w*|hindu|muslim|christian|sikh|caste|politic\w*|bjp|congress party|health|illness|disease|hospitali[sz]ed|pregnan\w*|gay|lesbian|age \d\d|aged \d\d|born (?:in|on)|net worth|salary)\b", re.I)
LEGAL = re.compile(r"\b(?:fraud|arrest\w*|charge ?sheet|convicted|court|lawsuit|sued|complaint|insolvency|nclt|sebi|ed raid|cheating|default(?:ed|er)?)\b", re.I)
WORK = re.compile(r"\b(?:found(?:er|ed|ing)|co-?found(?:er|ed|ing)|ceo|cto|coo|director|work(?:ed|ing|s)|joined|engineer|manager|head of|vice president|graduated?|alumn\w+|iit|iim|nit|bits|university|degree|acquired|exit(?:ed)?|raised|startup)\b", re.I)


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) > 15]


def employers(bio):
    """Proper names in the bio that a source could confirm."""
    skip = {"founder", "co", "ceo", "cto", "the", "previously", "worked", "at", "from", "studied", "india", "he", "she", "i", "we", "head", "engineer", "manager"}
    found = re.findall(r"\b(?:[A-Z][A-Za-z&]*|IIT|IIM|NIT|BITS)(?:\s+(?:[A-Z][A-Za-z&]*))*", bio or "")
    return [f for f in dict.fromkeys(found) if f.lower() not in skip and len(f) > 2][:12]


def run(name, company, bio="", directorships=None, disqualified=False, llm=None, client=None):
    """llm is accepted for a common shape but not used: wording comes straight from sources."""
    name, company = re.sub(r"\s+", " ", name).strip(), re.sub(r"\s+", " ", company).strip()
    out = {"company": company, "claims": [], "sources": [], "concerns": [], "notes": [], "searched": False}
    anchors = [company] + employers(bio)
    pages = []
    if market.enabled() or client:
        client = client or httpx.Client(timeout=30)
        out["searched"] = True
        try:
            for q in (f'"{name}" "{company}" founder', f'"{name}" {" ".join(anchors[1:3])} career'):
                pages += market.search(q, client)
        except httpx.HTTPError as exc:
            out["notes"].append(f"The search service didn't answer ({type(exc).__name__}).")
    else:
        out["notes"].append("No search key is set, so only your own entries were used. Add one to .env.")
    seen, skipped = set(), 0
    good = []
    for p in pages:
        body = squash(p["title"] + " " + p["text"])
        if p["url"] in seen:
            continue
        seen.add(p["url"])
        # The page must name the person and something they claim, or it may be a namesake.
        if squash(name) not in body or not any(squash(a) in body for a in anchors if a):
            skipped += 1
            continue
        good.append(p)
        for s in sentences(p["text"]):
            if squash(name.split()[-1]) not in squash(s) and squash(name.split()[0]) not in squash(s):
                continue
            if PRIVATE.search(s):
                continue
            entry = {"quote": s[:320], "url": p["url"], "site": httpx.URL(p["url"]).host}
            if LEGAL.search(s) and len(out["concerns"]) < 6:
                out["concerns"].append(entry)
            elif WORK.search(s) and len(out["sources"]) < 10:
                out["sources"].append(entry)
    for claim in employers(bio):
        hit = next((p for p in good if squash(claim) in squash(p["title"] + " " + p["text"])), None)
        out["claims"].append({"claim": claim, "found": bool(hit), "url": hit["url"] if hit else ""})
    if skipped:
        out["notes"].append(f"{skipped} page(s) were ignored because they may be about someone else with the same name.")
    if disqualified:
        out["concerns"].insert(0, {"quote": "Listed as a disqualified director on the MCA site (your entry).", "url": "https://www.mca.gov.in", "site": "www.mca.gov.in"})
    if directorships is not None and directorships > 5:
        out["notes"].append(f"{directorships} directorships. Ask how much time goes to this company.")
    if out["concerns"]:
        out["notes"].append("A concern here is a news or registry mention, not a finding. Ask the founder about it before you draw a conclusion.")
    return out
