"""Portfolio monitor and LP report agents. Plain arithmetic, no AI."""
from datetime import date

NUMBERS = ["revenue", "cash", "burn", "customers", "employees"]


def from_text(text, pack):
    """Read the numbers out of a founder's pasted update."""
    from . import extract
    from .schema import Page
    out = {}
    for c in extract.claims_by_rules([Page(file="update", number=1, text=text)], pack):
        key = "revenue" if c.metric == "mrr" else c.metric
        if key in NUMBERS and c.currency in (None, "INR"):
            out.setdefault(key, c.value)
    return out


def alerts(updates, today=None):
    """updates: newest first, each with month 'YYYY-MM' and the numbers."""
    today = today or date.today()
    if not updates:
        return [("major", "No update yet. Ask the founder for one.")]
    out, new = [], updates[0]
    year, month = map(int, new["month"].split("-"))
    late = (today.year - year) * 12 + today.month - month
    if late > 2:
        out.append(("major", f"Last update is {late} months old. Silence is often the first bad sign."))
    if new.get("cash") is not None and new.get("burn"):
        months = new["cash"] / new["burn"]
        if months < 12:
            out.append(("blocker" if months < 6 else "major", f"{months:.0f} months of cash left at the current burn."))
    if len(updates) > 1:
        old = updates[1]
        for key, label, worse in (("revenue", "Monthly revenue", -1), ("burn", "Burn", 1), ("customers", "Customers", -1), ("employees", "Team size", -1)):
            a, b = old.get(key), new.get(key)
            if a and b is not None and (b / a - 1) * worse >= 0.15:
                out.append(("major", f"{label} {'fell' if b < a else 'rose'} {abs(b / a - 1) * 100:.0f}% since {old['month']}."))
    if len(updates) > 2 and all(updates[i].get("revenue") for i in range(3)) and updates[0]["revenue"] < updates[1]["revenue"] < updates[2]["revenue"]:
        out.append(("major", "Revenue has fallen two updates in a row."))
    return out


def runway(u):
    return u["cash"] / u["burn"] if u and u.get("cash") is not None and u.get("burn") else None


def xirr(flows):
    """Yearly return for dated cash flows [(date, amount)]. None when it can't be worked out."""
    if len({d for d, _ in flows}) < 2 or not (any(a > 0 for _, a in flows) and any(a < 0 for _, a in flows)):
        return None
    start = min(d for d, _ in flows)
    value = lambda r: sum(a / (1 + r) ** ((d - start).days / 365) for d, a in flows)
    low, high = -0.9999, 100.0
    if value(low) * value(high) > 0:
        return None
    for _ in range(200):
        mid = (low + high) / 2
        if value(low) * value(mid) <= 0:
            high = mid
        else:
            low = mid
    return mid * 100


def summary(holdings, today=None):
    """holdings: dicts with cost, date, value and returned."""
    today = today or date.today()
    cost = sum(h["cost"] for h in holdings)
    value, back = sum(h["value"] for h in holdings), sum(h["returned"] for h in holdings)
    flows = [(h["date"], -h["cost"]) for h in holdings] + [(today, value + back)]
    young = bool(holdings) and (today - min(h["date"] for h in holdings)).days < 365
    return {"cost": cost, "value": value, "returned": back, "count": len(holdings),
            "tvpi": (value + back) / cost if cost else None, "dpi": back / cost if cost else None, "rvpi": value / cost if cost else None,
            "irr": None if young or back else xirr(flows), "irr_note": "IRR isn't shown in the first year, when it misleads." if young else
            ("IRR isn't shown because the dates of the money returned aren't recorded." if back else "")}
