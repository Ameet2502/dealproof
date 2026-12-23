"""Tracxn agent: uses Tracxn's own MCP service with the user's paid account.

The user signs in once on Tracxn's site. The app never sees the password, and keeps
itself signed in with the token Tracxn gives it. It doesn't open or scrape web pages.
Data stays in this team's private workspace. Each result costs one MCP credit."""
import base64
import hashlib
import json
import re
import secrets
import time
from urllib.parse import urlencode, urlsplit

import httpx

from . import sourcing, store
from .config import env
from .llm import LLMError

URL = env("TRACXN_MCP_URL", "https://platform.tracxn.com/mcp")
DAILY = int(env("TRACXN_DAILY_RESULTS", "20"))
TOOLS = ("search_companies", "search_funding_rounds")


class NotConnected(ValueError):
    pass


def _safe(url):
    """Sign-in details go only to Tracxn, over https."""
    u, home = urlsplit(url), urlsplit(URL)
    base = ".".join((home.hostname or "").split(".")[-2:])
    if u.scheme != home.scheme or not (u.hostname == home.hostname or (u.hostname or "").endswith("." + base)):
        raise NotConnected("The sign-in address isn't Tracxn's own, so it was not used.")
    return url


def _discover(client):
    root = "{0.scheme}://{0.netloc}".format(urlsplit(URL))
    path = urlsplit(URL).path.rstrip("/")
    for tail in (path, ""):  # Tracxn answers on the first, the plain address is the older style
        r = client.get(root + "/.well-known/oauth-protected-resource" + tail)
        if r.status_code == 200:
            break
    home = urlsplit(_safe((r.json().get("authorization_servers") or [root])[0]) if r.status_code == 200 else root)
    r = client.get(f"{home.scheme}://{home.netloc}/.well-known/oauth-authorization-server{home.path.rstrip('/')}")
    r.raise_for_status()
    return r.json()


def begin(team, back, client=None):
    """Returns the Tracxn page to send the user to."""
    client = client or httpx.Client(timeout=20)
    meta = _discover(client)
    for k in ("authorization_endpoint", "token_endpoint", "registration_endpoint"):
        _safe(meta[k])
    r = client.post(meta["registration_endpoint"], json={"client_name": "DealProof", "redirect_uris": [back], "grant_types": [g for g in ("authorization_code", "refresh_token") if g in meta.get("grant_types_supported", ["authorization_code", "refresh_token"])],
                                                         "response_types": ["code"], "token_endpoint_auth_method": "none"})
    r.raise_for_status()
    app, verifier, state = r.json(), secrets.token_urlsafe(64), secrets.token_urlsafe(24)
    store.save_link(team, "tracxn", {"client_id": app["client_id"], "client_secret": app.get("client_secret"), "verifier": verifier, "state": state, "back": back, "token_endpoint": meta["token_endpoint"]})
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    ask = {"response_type": "code", "client_id": app["client_id"], "redirect_uri": back, "state": state, "code_challenge": challenge, "code_challenge_method": "S256", "resource": URL}
    if meta.get("scopes_supported"):
        ask["scope"] = " ".join(meta["scopes_supported"])
    return meta["authorization_endpoint"] + "?" + urlencode(ask)


def _token(link, body, client):
    body |= {"client_id": link["client_id"], "resource": URL}
    if link.get("client_secret"):
        body["client_secret"] = link["client_secret"]
    r = client.post(_safe(link["token_endpoint"]), data=body)
    if r.status_code >= 400:
        raise NotConnected("Tracxn didn't accept the sign-in. Connect it again.")
    got = r.json()
    return {"access": got["access_token"], "refresh": got.get("refresh_token") or link.get("refresh"), "until": time.time() + int(got.get("expires_in") or 3600) - 60}


def finish(team, code, state, client=None):
    link = store.get_link(team, "tracxn")
    if not link.get("state") or not secrets.compare_digest(link["state"], state or ""):
        raise NotConnected("That sign-in didn't start here. Press Connect Tracxn again.")
    got = _token(link, {"grant_type": "authorization_code", "code": code, "redirect_uri": link["back"], "code_verifier": link["verifier"]}, client or httpx.Client(timeout=20))
    store.save_link(team, "tracxn", {k: v for k, v in link.items() if k not in ("state", "verifier")} | got)


def connected(team):
    return bool(env("TRACXN_TOKEN") or store.get_link(team, "tracxn").get("access"))


def disconnect(team):
    store.save_link(team, "tracxn", {})


class Session:
    """The few MCP calls needed: start, list the tools, call one."""

    def __init__(self, team, client=None):
        self.client, self.n, self.session = client or httpx.Client(timeout=60), 0, None
        self.token = env("TRACXN_TOKEN")
        if not self.token:
            link = store.get_link(team, "tracxn")
            if not link.get("access"):
                raise NotConnected("Tracxn isn't connected.")
            if link["until"] < time.time():
                if not link.get("refresh"):
                    raise NotConnected("The Tracxn sign-in ran out. Connect it again.")
                link |= _token(link, {"grant_type": "refresh_token", "refresh_token": link["refresh"]}, self.client)
                store.save_link(team, "tracxn", link)
            self.token = link["access"]
        self.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "dealproof", "version": "0.3"}})
        self.call("notifications/initialized", notify=True)

    def call(self, method, params=None, notify=False):
        head = {"Authorization": f"Bearer {self.token}", "Accept": "application/json, text/event-stream"} | ({"Mcp-Session-Id": self.session} if self.session else {})
        body = {"jsonrpc": "2.0", "method": method} | ({"params": params} if params else {})
        if not notify:
            self.n += 1
            body["id"] = self.n
        r = self.client.post(URL, headers=head, json=body)
        if r.status_code in (401, 403):
            raise NotConnected("Tracxn refused the request. Check that your plan includes MCP, then connect it again.")
        r.raise_for_status()
        self.session = r.headers.get("mcp-session-id") or self.session
        if notify:
            return None
        if "event-stream" in r.headers.get("content-type", ""):
            replies = [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:") and line[5:].strip()]
            reply = next((x for x in replies if x.get("id") == self.n), {})
        else:
            reply = r.json()
        if reply.get("error"):
            raise ValueError(f"Tracxn said: {str(reply['error'].get('message'))[:200]}")
        return reply.get("result") or {}


PROMPT = """Fill in the arguments for one search tool, using its JSON schema. Ask only for what the request says. Use no field that isn't in the schema.
Return JSON: {"arguments": {...}}"""


def arguments(tool, brief, limit, llm=None):
    """Tracxn publishes the exact fields only to signed-in clients, so read them live."""
    schema = tool.get("inputSchema") or {}
    fields, need = schema.get("properties") or {}, set(schema.get("required") or [])
    words = " ".join([*brief["stages"][:1], *[x.split(" / ")[-1] for x in brief["sectors"]], "startups in India"])
    args = {}
    if llm:
        try:
            got = llm.json(PROMPT, f"REQUEST: {words}, newest funding first, at most {limit} results\n\nTOOL: {tool['name']}: {tool.get('description', '')[:1500]}\n\nSCHEMA: {json.dumps(schema)[:12000]}").get("arguments")
            args = {k: v for k, v in got.items() if k in fields} if isinstance(got, dict) else {}
        except LLMError:
            pass
    if not args:
        text = next((k for k in ("query", "q", "search", "search_query", "keyword", "keywords", "text") if fields.get(k, {}).get("type") == "string"), None)
        if text:
            args[text] = words
    for k in ("limit", "size", "page_size", "max_results", "count"):
        if fields.get(k, {}).get("type") in ("integer", "number"):
            args[k] = min(limit, int(fields[k].get("maximum") or limit))
            break
    missing = need - set(args)
    if missing:
        raise ValueError(f"Tracxn's search needs {', '.join(sorted(missing))}. Add an AI model so the app can fill it in.")
    return args


def _rows(result):
    """Company rows, wherever they sit in the reply."""
    piles = [result.get("structuredContent")]
    for c in result.get("content") or []:
        if c.get("type") == "text":
            try:
                piles.append(json.loads(c["text"]))
            except ValueError:
                pass
    while piles:
        x = piles.pop(0)
        if isinstance(x, list) and x and all(isinstance(i, dict) for i in x):
            return x
        if isinstance(x, dict):
            piles += list(x.values())
    return []


def _flat(value):
    if isinstance(value, dict):
        return value.get("name") or value.get("value") or value.get("amount") or value.get("text")
    if isinstance(value, list):
        return ", ".join(str(_flat(v)) for v in value[:5] if _flat(v))
    return value


def find(team, brief, llm=None, client=None, usd_inr=None):
    """Returns (startups, note). Read only, and never more than the daily limit."""
    s = Session(team, client)
    tools = {t["name"]: t for t in s.call("tools/list").get("tools") or []}
    tool = next((tools[n] for n in TOOLS if n in tools), None)
    if not tool:
        raise ValueError("Tracxn's search tool wasn't offered to this account.")
    result = s.call("tools/call", {"name": tool["name"], "arguments": arguments(tool, brief, DAILY, llm)})
    if result.get("isError"):
        raise ValueError("Tracxn couldn't run that search.")
    out = []
    for row in _rows(result)[:DAILY]:
        item = {}
        for k, v in row.items():
            name = sourcing.match(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", k).replace("_", " "))
            name = name[0] if isinstance(name, tuple) else name
            v = _flat(v)
            if not name or v in (None, "") or name in item:
                continue
            if name in sourcing.NUMBERS:
                n = sourcing.number(v)
                usd = "usd" in k.lower() or "$" in str(v)
                if n is None or (usd and not usd_inr):
                    continue  # a dollar figure without a rate would be stored as rupees
                v = n * usd_inr if usd else n
            elif name in sourcing.COUNTS:
                v = sourcing.number(v)
            elif name == "last_round_date":
                v = sourcing.day(v)
            else:
                v = re.sub(r"\s+", " ", str(v))[:400]
            if v not in (None, ""):
                item[name] = v
        if item.get("name"):
            out.append(sourcing.tidy(item))
    return out, f"{len(out)} companies from Tracxn"
