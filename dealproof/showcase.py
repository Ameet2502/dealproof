"""What anyone can see without signing in, when PUBLIC=1.

It is built only from the facts VC Daily already shows on its own public page, plus the first look, which reads public pages.
Decks, deal checks, imported lists, decisions, contacts and settings never reach this file. Nothing here can change anything or spend a key."""
import logging
import threading
import time

from . import bridge, config, store

log = logging.getLogger("dealproof")
KEEP = 300  # seconds a list is reused, so a crowd of visitors is one question to the database
PULL_EVERY = 6 * 3600
FACTS = ("name", "about", "sector", "subsector", "city", "country", "founders", "stage", "round_text", "last_round_date", "investors", "website", "news_url")
_kept, _pulled, _lock = {}, {}, threading.Lock()


def team():
    """The team whose finds are shown."""
    return next(iter(config.teams().values()), None) if config.PUBLIC else None


def look_of(found):
    """The first look without its open doubts: an automatic remark about a real company is for the team to check, not to publish."""
    if not found:
        return None
    checks = [{k: c.get(k, "") for k in ("what", "state", "said", "quote", "url", "site")} for c in found.get("checks", []) if c.get("state") in ("good", "claim")]
    return {"checks": checks, "more": len(checks) < len(found.get("checks", [])), "at": found.get("at", "")[:10], "pages": found.get("pages", 0), "call": found.get("verdict") == "Worth a first call"}


def rows(name):
    """Every startup that may be shown: worth a call first, then the newest."""
    at, kept = _kept.get(name, (0, None))
    if kept is not None and time.monotonic() - at < KEEP:
        return kept
    out = []
    for s in store.list_startups(name):
        shown = s.get("open")
        if s["demo"] or not isinstance(shown, dict):
            continue
        out.append({"sector": "Other", "subsector": ""} | {k: shown[k] for k in FACTS if shown.get(k)} | {"id": s["id"], "look": look_of(s.get("look"))})
    out.sort(key=lambda s: s.get("last_round_date", ""), reverse=True)
    out.sort(key=lambda s: (not (s["look"] or {}).get("call"), not s["look"]))  # no score here: public news rarely holds the accounts a score needs
    _kept[name] = (time.monotonic(), out)
    return out


def refresh(name):
    """Brings in VC Daily's list in the background when the last time was hours ago. The visitor never waits for it."""
    if bridge.ENV_OFF or not name:
        return
    with _lock:
        if time.monotonic() - _pulled.get(name, -PULL_EVERY) < PULL_EVERY:
            return
        _pulled[name] = time.monotonic()

    def work():
        try:
            bridge.pull(name)
            _kept.pop(name, None)
        except Exception:
            log.warning("VC Daily's list could not be brought in", exc_info=True)
            _pulled[name] = time.monotonic() - PULL_EVERY + 600  # try again in ten minutes
    threading.Thread(target=work, daemon=True).start()
