"""India: lakh and crore, April to March years, CIN, MCA, GST, EPFO, FEMA."""
import re
from datetime import date

from ..schema import INDEPENDENT, Flag

NAME = "India"
CURRENCY = "INR"
SYMBOL = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}

_SCALE = {
    "crore": 1e7, "crores": 1e7, "cr": 1e7, "crs": 1e7,
    "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "l": 1e5,
    "k": 1e3, "thousand": 1e3, "thousands": 1e3, "hundreds": 1e2,
    "m": 1e6, "mn": 1e6, "million": 1e6, "bn": 1e9, "b": 1e9, "billion": 1e9,
}
_INDIAN = {"crore", "crores", "cr", "crs", "lakh", "lakhs", "lac", "lacs"}
MONEY = re.compile(
    r"(?P<cur>[₹€£]|(?<![A-Za-z])(?:Rs\.?|INR|US\$|USD|EUR|GBP)|\$)?\s*(?P<num>\d[\d,]*(?:\.\d+)?)\s*"
    r"(?P<scale>crores?|crs?|lakhs?|lacs?|million|billion|thousand|mn|bn|[LMKB])?(?![A-Za-z0-9])", re.I)


def find_money(text):
    """Every amount in the text as (value, currency, matched text, position)."""
    out = []
    for m in MONEY.finditer(text):
        cur, scale = (m["cur"] or "").upper(), (m["scale"] or "").lower()
        if not cur and scale not in _INDIAN:
            continue  # a bare number is not money
        currency = "USD" if "$" in cur or cur == "USD" else "EUR" if cur in ("€", "EUR") else "GBP" if cur in ("£", "GBP") else "INR"
        value = float(m["num"].replace(",", "")) * _SCALE.get(scale, 1)
        out.append((value, currency, m.group(0).strip(), m.start()))
    return out


def money(value, currency="INR"):
    if value is None:
        return "not stated"
    sign, value = ("-" if value < 0 else ""), abs(value)
    if currency != "INR":
        s = f"{value / 1e6:.2f}".rstrip("0").rstrip(".") + "M" if value >= 1e6 else f"{value:,.0f}"
        return f"{sign}{SYMBOL.get(currency, currency + ' ')}{s}"
    for size, word in ((1e7, "crore"), (1e5, "lakh")):
        if value >= size:
            return f"{sign}₹{f'{value / size:.2f}'.rstrip('0').rstrip('.')} {word}"
    return f"{sign}₹{value:,.0f}"


PERIOD = re.compile(
    r"\bFY\s*'?(?P<a>20\d\d|\d\d)(?:\s*[-/–]\s*'?(?P<b>20\d\d|\d\d))?\b"
    r"|\b(?P<c>20\d\d)\s*[-–]\s*(?P<d>\d\d)\b"
    r"|31(?:st)?[\s./-]*(?:March|Mar|03)[\s,./-]*(?P<e>20\d\d)"
    r"|\b(?:March|Mar)\.?\s+31(?:st)?\s*,?\s*(?P<f>20\d\d)", re.I)


def find_periods(text):
    """Financial years as FY2025 (the year that ends in March 2025), with positions."""
    out = []
    for m in PERIOD.finditer(text):
        end = m["b"] or m["a"] or m["d"] or m["e"] or m["f"]
        if m["d"] and (int(m["d"]) != (int(m["c"]) + 1) % 100):
            continue
        year = int(end)
        out.append((f"FY{year if year > 100 else 2000 + year}", m.start()))
    return out


def current_fy(today=None):
    today = today or date.today()
    return today.year + (today.month > 3)


CIN = re.compile(r"\b([LU])(\d{5})([A-Z]{2})(\d{4})([A-Z]{3})(\d{6})\b")


def find_company_id(text):
    m = CIN.search(text.upper())
    return m.group(0) if m else None


def company_id_facts(cin):
    m = CIN.fullmatch(cin or "")
    return {"listed": m[1] == "L", "state": m[3], "year": int(m[4])} if m else {}


def clean_name(name):
    name = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower())
    drop = {"private", "pvt", "limited", "ltd", "llp", "india", "the", "technologies",
            "technology", "tech", "labs", "solutions", "services"}
    words = name.split()
    return " ".join(w for w in words if w not in drop) or " ".join(words)


# Shown on the "Check public records" form. Results entered there count as independent.
LOOKUPS = [
    {"site": "MCA company search", "url": "https://www.mca.gov.in", "cost": "Free",
     "how": "Open MCA Services, then Company Master Data. Search by name or CIN.",
     "fields": [("legal_name", "Registered company name", "text"), ("cin", "CIN", "text"),
                ("company_status", "Status (Active, Strike off...)", "text"),
                ("incorporation_date", "Date of incorporation", "date"),
                ("last_balance_sheet", "Date of last balance sheet", "date"),
                ("open_charges", "Total open charges, i.e. secured loans (₹)", "money"),
                ("disqualified_directors", "Disqualified directors (number)", "number")]},
    {"site": "GST taxpayer search", "url": "https://services.gst.gov.in/services/searchtp", "cost": "Free",
     "how": "Enter the GSTIN printed on the startup's invoices.",
     "fields": [("gst_status", "GST status (Active, Cancelled...)", "text"),
                ("gst_legal_name", "Legal name on GST", "text")]},
    {"site": "EPFO establishment search", "url": "https://www.epfindia.gov.in", "cost": "Free",
     "how": "Search the establishment, then open payment details for the latest month.",
     "fields": [("epfo_count", "Employees in the latest month", "number")]},
    {"site": "eCourts and IP India", "url": "https://services.ecourts.gov.in", "cost": "Free",
     "how": "Search the registered name for cases. Check trademarks at ipindia.gov.in.",
     "fields": [("court_cases", "Open cases against the company (number)", "number"),
                ("trademark_owner", "Owner of the brand's trademark", "text")]},
]

DOCUMENTS = [
    ("filed_accounts", "Last two years of filed accounts (form AOC-4)", ("revenue",)),
    ("annual_return", "Latest annual return with shareholding (form MGT-7)", ("founder_shareholding",)),
    ("gst_returns", "GST returns for the last 12 months", ("gst_monthly_sales",)),
    ("ip_assignment", "Signed IP assignment from every founder", ("ip_assigned",)),
]

ASK = {
    "founder_shareholding": "Ask for the latest annual return (form MGT-7).", "employees": "Check the EPFO site or ask for the payroll register.",
    "funding_raised": "Ask for the share allotment filings (form PAS-3) or the shareholder register.",
    "no_debt": "Check open charges on the MCA site.", "no_litigation": "Search the registered name on eCourts.",
    "arr": "Ask for GST returns and a customer billing list.", "growth_month": "This is monthly growth, which yearly accounts can't show. Ask for monthly GST returns.",
    "loan_place": "registry",
}

# States that share a land border with India. Investors from these need government approval.
LAND_BORDER = ("china", "hong kong", "bangladesh", "pakistan", "bhutan", "nepal", "myanmar", "afghanistan")


def _yes(fact):
    return (fact.text or "").strip().lower() in {"yes", "true", "y"} if fact and fact.text else None


def red_flags(facts, get, today=None):
    """Checks on the company itself, whatever the deck says."""
    today = today or date.today()
    flags = []

    def add(severity, title, detail, fact=None):
        flags.append(Flag(severity=severity, title=title, detail=detail, source=fact.where() if fact else ""))

    f = get("company_status")
    if f and f.text and "active" not in f.text.lower():
        add("blocker", "Company is not active", f"The registry lists its status as {f.text!r}.", f)
    f = get("disqualified_directors")
    if f and f.value:
        add("blocker", "Disqualified director", f"{f.value:.0f} director(s) are on the disqualified list. They may not be able to sign the round's filings.", f)
    f = get("gst_status")
    if f and f.text and "active" not in f.text.lower():
        add("major", "GST registration is not active", f"Status: {f.text}. A company billing customers normally needs an active registration.", f)
    f, name = get("gst_legal_name"), get("legal_name")
    if f and name and clean_name(f.text) != clean_name(name.text):
        add("major", "GST is registered to a different name", f"GST shows {f.text!r}; the company is {name.text!r}. Ask which entity bills customers.", f)
    f = get("last_balance_sheet")
    if f and f.text:
        try:
            filed = date.fromisoformat(f.text)
            # Accounts for a March year end are normally filed by the end of October.
            due = today.year if today.month >= 11 else today.year - 1
            if filed.year < due:
                add("major", "Annual filing looks overdue", f"The last filed balance sheet is dated {f.text}. Accounts to March {due} should normally be on record by now.", f)
        except ValueError:
            pass
    f = get("foreign_parent")
    if f and f.text:
        add("major", "Foreign parent company", f"The Indian company belongs to {f.text}. Indian filings show only part of the business, so ask for group accounts and which company the investment goes into.", f)
    f, filed = get("foreign_investment"), get("fc_gpr_filed")
    if f and f.value and _yes(filed) is not True:
        said = "The documents say FC-GPR was not filed" if _yes(filed) is False else "No FC-GPR filing was provided"
        add("major", "Foreign investment without proof of FC-GPR", f"{money(f.value)} came from abroad. {said}. It is due within 30 days of allotting shares, and late filing brings penalties.", filed or f)
    f = get("investor_country")
    if f and any(c in (f.text or "").lower() for c in LAND_BORDER):
        add("blocker", "Investor country may need government approval", f"An existing investor is from {f.text}. Investment from countries that share a land border with India can need prior approval. Have a lawyer check the current rule.", f)
    f = get("ip_assigned")
    if _yes(f) is False:
        add("major", "IP not assigned to the company", "The founders have not signed over the IP. The company may not own its product.", f)
    f, name = get("trademark_owner"), get("legal_name")
    if f and f.text and name and clean_name(f.text) != clean_name(name.text):
        add("major", "Brand is owned by someone else", f"The trademark belongs to {f.text!r}, not the company.", f)
    f = get("cap_table_total")
    if f and f.value and abs(f.value - 100) > 0.5:
        add("major", "Cap table doesn't add up", f"The shareholdings add up to {f.value:g}%, not 100%.", f)
    f = get("statutory_dues")
    if f and f.value:
        add("major", "Unpaid statutory dues", f"{money(f.value)} of tax, GST, TDS or PF dues is outstanding.", f)
    f = get("court_cases")
    if f and f.value:
        add("minor", "Court cases on record", f"{f.value:.0f} open case(s). Ask what they are and what the worst outcome would cost.", f)
    return flags


def data_age_note(facts):
    years = [int(f.period[2:]) for f in facts if f.key == "revenue" and f.period]
    if not years:
        return "No filed accounts were provided, so no revenue figure could be checked."
    return (f"The newest accounts cover the year to March {max(years)}. "
            "Anything the founders say about later months can't be confirmed from them.")
