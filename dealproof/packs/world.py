"""Companies outside India: their own currency, calendar or fiscal years, and no Indian registers.
It reuses the number reader of the India pack, which already knows dollars, euros and pounds."""
import re

from ..schema import Flag
from .india import (_SCALE, MONEY, company_id_facts as _none, current_fy, find_company_id, find_money, money)  # noqa: F401

NAME = "the company's own country"
CURRENCY = "USD"
SYMBOL = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹"}
PERIOD = re.compile(r"\bFY\s*'?(?P<a>20\d\d|\d\d)(?:\s*[-/–]\s*'?(?P<b>20\d\d|\d\d))?\b|(?<![\d,.$€£₹-])(?P<c>20[0-4]\d)(?![\d,%]|\.\d)", re.I)


def find_periods(text):
    """Any year, as FY2025. A foreign company's year is named by the year it ends in."""
    out = []
    for m in PERIOD.finditer(text):
        year = int(m["b"] or m["a"] or m["c"])
        out.append((f"FY{year if year > 100 else 2000 + year}", m.start()))
    return out


def company_id_facts(text):
    return {}


def clean_name(name):
    words = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower()).split()
    drop = {"inc", "llc", "ltd", "limited", "gmbh", "ag", "ug", "corp", "corporation", "co", "company", "bv", "sas", "sarl", "srl", "oy", "ab", "aps", "pte", "pty", "plc", "the", "technologies", "technology", "tech", "labs", "holdings"}
    return " ".join(w for w in words if w not in drop) or " ".join(words)


LOOKUPS = []
DOCUMENTS = [
    ("filed_accounts", "Last two years of accounts, reviewed or audited if they exist", ("revenue",)),
    ("cap_table", "Current cap table with every note and option", ("founder_shareholding",)),
    ("customer_list", "Customer list with contract values", ("active_customers",)),
    ("ip_assignment", "Signed IP assignment from every founder", ("ip_assigned",)),
]
ASK = {
    "founder_shareholding": "Ask for the current cap table.", "employees": "Ask for the payroll register.",
    "funding_raised": "Ask for the signed share purchase agreements or the cap table.",
    "no_debt": "Ask for the balance sheet and a list of every loan and convertible note.",
    "no_litigation": "Search the courts and company register of its own country.",
    "arr": "Ask for the billing export and the contracts behind it.", "growth_month": "This is monthly growth, which yearly accounts can't show. Ask for monthly billing figures.",
    "loan_place": "records",
}


def red_flags(facts, get, today=None):
    flags = []
    f = get("ip_assigned")
    if f and (f.text or "").strip().lower().startswith("n"):
        flags.append(Flag(severity="major", title="IP not assigned to the company", detail="The founders have not signed over the IP. The company may not own its product.", source=f.where()))
    f = get("cap_table_total")
    if f and f.value and abs(f.value - 100) > 0.5:
        flags.append(Flag(severity="major", title="Cap table doesn't add up", detail=f"The shareholdings add up to {f.value:g}%, not 100%.", source=f.where()))
    f = get("court_cases")
    if f and f.value:
        flags.append(Flag(severity="minor", title="Court cases on record", detail=f"{f.value:.0f} open case(s). Ask what they are and what the worst outcome would cost.", source=f.where()))
    return flags


def data_age_note(facts):
    years = [int(f.period[2:]) for f in facts if f.key == "revenue" and f.period]
    if not years:
        return "No accounts were provided, so no revenue figure could be checked."
    return f"The newest accounts cover the year that ends in {max(years)}. Anything the founders say about later months can't be confirmed from them."
