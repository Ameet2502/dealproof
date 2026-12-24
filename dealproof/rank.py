"""Scoring agent: scores each startup on seven parameters, then orders the review queue.

Every score is worked out from the startup's own numbers and carries its reason.
A parameter with no data stays blank. It is never guessed, and it lowers how sure
the total is. This ranks what to look at first. It doesn't predict winners."""
from datetime import date
from statistics import median

PARTS = {
    "fundamentals": ("Fundamentals", "Revenue growth and margin", 25),
    "balance": ("Balance sheet", "Cash runway and debt", 15),
    "market": ("Market trend", "Is money and news moving into this subsector?", 15),
    "competition": ("Competition", "How crowded the subsector is", 10),
    "ask": ("The ask", "Price and round size for what's been built", 15),
    "fit": ("Fit with you", "Your sectors, stage, city and cheque", 15),
    "evidence": ("Evidence", "How much of the story is backed by records", 5),
}
DEFAULT = {k: v[2] for k, v in PARTS.items()}
SURE = 0.5  # with less of the data known, no total is shown: 98 of 100 from two facts misleads
STAGES = ["pre-seed", "seed", "pre-series a", "series a", "series b", "later"]


def stage_of(text):
    t = (text or "").lower().replace("_", " ")
    for words, stage in ((("pre-seed", "pre seed", "preseed", "angel", "idea"), "pre-seed"), (("pre-series a", "pre series a"), "pre-series a"),
                         (("series a",), "series a"), (("series b",), "series b"), (("series c", "series d", "series e", "late", "public", "growth"), "later"), (("seed",), "seed")):
        if any(w in t for w in words):
            return stage
    return ""


def scale(x, points):
    """Straight lines between (value, score) points."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def mean(pairs):
    pairs = [p for p in pairs if p]
    return (sum(p[0] for p in pairs) / len(pairs), "; ".join(p[1] for p in pairs)) if pairs else (None, "")


def fundamentals(s, _):
    rev, prev, profit = s.get("revenue"), s.get("prev_revenue"), s.get("profit")
    growth = margin = None
    if rev and prev and prev > 0:
        g = (rev / prev - 1) * 100
        growth = (scale(g, [(-20, 0), (0, 20), (50, 50), (100, 75), (200, 100)]), f"revenue {'up' if g >= 0 else 'down'} {abs(g):.0f}%")
        if rev < 5e6:
            growth = (growth[0] * 0.8, growth[1] + " from a small base")
    if rev and profit is not None and rev > 0:
        m = profit / rev * 100
        margin = (scale(m, [(-200, 0), (-100, 20), (-40, 50), (0, 80), (15, 100)]), f"net margin {m:.0f}%")
    score, why = mean([growth, margin])
    return score, why or "No two years of revenue, and no profit figure"


def balance(s, _):
    cash, burn, debt, rev = s.get("cash"), s.get("burn"), s.get("debt"), s.get("revenue")
    if burn is None and s.get("profit") is not None and s["profit"] < 0:
        burn = -s["profit"] / 12
    run = lend = None
    if cash is not None and burn:
        months = cash / burn
        run = (scale(months, [(0, 0), (6, 25), (12, 60), (18, 85), (24, 100)]), f"{months:.0f} months of cash")
    elif cash is not None and s.get("profit") is not None and s["profit"] >= 0:
        run = (95, "profitable, so not burning cash")
    if debt is not None:
        ratio = debt / rev if rev else (0 if debt == 0 else 2)
        lend = (scale(ratio, [(0, 100), (0.25, 70), (0.6, 35), (1.5, 0)]), "no debt" if debt == 0 else f"debt is {ratio * 100:.0f}% of revenue" if rev else "has debt and no revenue figure")
    score, why = mean([run, lend])
    return score, why or "No cash, burn or debt figures"


def market(s, ctx):
    t = ctx["trends"].get((s.get("sector"), s.get("subsector")))
    if not t or t["score"] is None:  # too little on the subsector, so use the whole sector
        t = ctx["trends"].get((s.get("sector"), ""))
        t = t and t | {"why": "across all of " + s["sector"] + ": " + t["why"]}
    return (t["score"], t["why"]) if t and t["score"] is not None else (None, "Not enough news or funding data on this subsector yet")


def competition(s, ctx):
    n = s.get("competitors")
    if n is not None:
        return scale(n, [(0, 55), (3, 80), (10, 65), (40, 35), (150, 10)]), f"{n} competitors listed" + (". None listed can also mean no market" if n == 0 else "")
    peers = ctx["peers"].get((s.get("sector"), s.get("subsector")), [])
    funded = [p for p in peers if p is not s and p.get("funding")]
    if len(peers) < 4:
        return None, "Too few peers in your list to judge"
    better = sum(1 for p in funded if p["funding"] > (s.get("funding") or 0))
    return scale(better / len(peers), [(0, 90), (0.3, 65), (0.7, 35), (1, 20)]), f"{better} of {len(peers) - 1} peers in your list have raised more"


def ask(s, ctx):
    rev, price, want = s.get("revenue"), s.get("valuation"), s.get("ask")
    multiple = size = None
    if price and rev and rev > 0:
        x = price / rev
        peers = [p["valuation"] / p["revenue"] for p in ctx["peers"].get((s.get("sector"), s.get("subsector")), []) if p is not s and p.get("valuation") and p.get("revenue")]
        if len(peers) >= 3:
            mid = median(peers)
            multiple = (scale(x / mid, [(0.4, 100), (1, 60), (2, 20), (3, 0)]), f"priced at {x:.0f}x revenue, against {mid:.0f}x for peers")
        else:
            multiple = (scale(x, [(3, 95), (10, 65), (25, 35), (60, 5)]), f"priced at {x:.0f}x revenue")
    if want and price and price > want:
        sold = want / price * 100
        size = (scale(sold, [(3, 60), (10, 90), (20, 90), (30, 45), (45, 10)]), f"selling {sold:.0f}%")
    elif want and rev:
        x = want / rev
        size = (scale(x, [(0.5, 90), (2, 70), (6, 40), (15, 10)]), f"raising {x:.1f}x yearly revenue")
    score, why = mean([multiple, size])
    return score, why or "No price or round size given"


def fit(s, ctx):
    p, points, why = ctx["profile"], [], []
    if p.get("sectors"):
        full = f"{s.get('sector')} / {s.get('subsector')}"
        hit = full in p["sectors"] or s.get("sector") in p["sectors"]
        points.append(100 if hit else 0)
        why.append("in your sectors" if hit else "outside your sectors")
    if p.get("stages") and stage_of(s.get("stage")):
        hit = stage_of(s["stage"]) in p["stages"]
        points.append(100 if hit else 15)
        why.append("your stage" if hit else f"{s['stage']} isn't your stage")
    if p.get("cities") and s.get("city"):
        hit = any(c.lower() in s["city"].lower() for c in p["cities"])
        points.append(100 if hit else 40)
        why.append("in your city list" if hit else "outside your city list")
    if p.get("cheque_max") and s.get("ask"):
        hit = s["ask"] >= (p.get("cheque_min") or 0) and s["ask"] * 0.05 <= p["cheque_max"]
        points.append(100 if hit else 20)
        why.append("round suits your cheque" if hit else "round doesn't suit your cheque")
    return (sum(points) / len(points), ", ".join(why)) if points else (None, "Set what you look for to use this")


def evidence(s, _):
    c = s.get("checks")
    if c:
        total = sum(c.values()) or 1
        score = (c["verified"] * 100 + c["supported"] * 70 + c["not_proven"] * 25) / total
        return score, f"{c['contradicted']} of {total} deck claims contradicted" if c["contradicted"] else f"{c['verified'] + c['supported']} of {total} deck claims hold up"
    have = sum(s.get(k) is not None for k in ("revenue", "prev_revenue", "profit", "cash", "funding", "valuation", "employees"))
    return (15 + have * 5, f"{have} of 7 key numbers known, none checked") if have else (None, "Nothing to check yet")


RULES = {"fundamentals": fundamentals, "balance": balance, "market": market, "competition": competition, "ask": ask, "fit": fit, "evidence": evidence}


def score_one(s, ctx, weights):
    parts, got, weight_known, weight_all = {}, 0.0, 0.0, 0.0
    for key, rule in RULES.items():
        value, why = rule(s, ctx)
        w = weights.get(key, 0)
        weight_all += w
        if value is not None:
            value = max(0.0, min(100.0, value))
            got += value * w
            weight_known += w
        parts[key] = {"score": None if value is None else round(value), "why": why}
    total = got / weight_known if weight_known else 0
    known = weight_known / weight_all if weight_all else 0
    # Pull a score with little behind it towards the middle, so gaps don't win.
    priority = total * known + 40 * (1 - known)
    return {"total": round(total), "known": round(known * 100), "sure": known >= SURE, "priority": round(priority, 1), "parts": parts, "review": reasons(s, parts, total, known)}


def reasons(s, parts, total, known):
    """Why a person should look at this one."""
    out, c = [], s.get("checks")
    if c and c["contradicted"]:
        out.append(("warn", f"{c['contradicted']} deck claim(s) contradicted by records"))
    p = parts["balance"]
    if p["score"] is not None and p["score"] < 30:
        out.append(("warn", "Weak balance sheet: " + p["why"]))
    if s.get("revenue") and s.get("prev_revenue") and s["prev_revenue"] > 0 and s["revenue"] / s["prev_revenue"] > 6:
        out.append(("warn", "Revenue grew more than six times. Check the figure"))
    if total >= 65 and known >= 0.6:
        best = max((k for k in parts if parts[k]["score"] is not None and k not in ("fit", "evidence", "market")), key=lambda k: parts[k]["score"], default=None)
        if best:
            out.append(("good", f"Strongest on {PARTS[best][0].lower().removeprefix('the ')}: {parts[best]['why']}"))
    if known < 0.5:
        out.append(("ask", "Missing: " + ", ".join(PARTS[k][0].lower() for k, v in parts.items() if v["score"] is None)))
    if parts["fit"]["score"] is not None and parts["fit"]["score"] >= 80 and total < 65:
        out.append(("good", "Fits what you look for"))
    return out


def context(startups, profile, trends):
    peers = {}
    for s in startups:
        peers.setdefault((s.get("sector"), s.get("subsector")), []).append(s)
    return {"peers": peers, "profile": profile, "trends": trends}


def queue(startups, profile, trends, weights=None):
    ctx, weights = context(startups, profile, trends), weights or DEFAULT
    rows = [s | {"rating": score_one(s, ctx, weights)} for s in startups]
    return sorted(rows, key=lambda r: (-r["rating"]["priority"], r["name"].lower()))


def trends(startups, news, today=None):
    """Is a subsector heating up? Uses funding dates in your list and news counts.
    news: [(sector, subsector, date)]"""
    today, out = today or date.today(), {}
    keys = {(s.get("sector"), s.get("subsector")) for s in startups} | {(a, b) for a, b, _ in news}
    keys |= {(k[0], "") for k in keys}
    def age(s):
        try:
            return (today - date.fromisoformat((s.get("last_round_date") or "")[:10])).days
        except ValueError:
            return None
    dated = [(s, age(s)) for s in startups if age(s) is not None]
    goes_back = any(a > 365 for _, a in dated)  # a list of only new rounds, like a daily news feed, has no year before to compare with
    belongs = lambda sector, sub, key: sector == key[0] and key[1] in ("", sub)
    for key in keys:
        if not key[0] or key[0] == "Other":
            continue
        ages = [a for s, a in dated if belongs(s.get("sector"), s.get("subsector"), key)]
        new, old = sum(0 <= a <= 365 for a in ages), sum(365 < a <= 730 for a in ages)
        heard = [(today - d).days for a, b, d in news if belongs(a, b, key)]
        recent, before = sum(0 <= a <= 14 for a in heard), sum(14 < a <= 28 for a in heard)
        parts = []
        if new + old >= 4 and goes_back:
            parts.append((scale((new + 1) / (old + 1), [(0.3, 10), (0.7, 35), (1, 50), (1.5, 70), (3, 95)]), f"{new} rounds in the last year, {old} the year before"))
        if recent + before >= 5 and before:
            parts.append((scale((recent + 1) / (before + 1), [(0.3, 20), (1, 50), (2, 80), (4, 95)]), f"{recent} news stories in two weeks, {before} in the two before"))
        score, why = mean(parts)
        out[key] = {"score": score, "why": why, "rounds": new, "rounds_before": old, "news": recent}
    return out
