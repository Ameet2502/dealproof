"""Agent 3: the verifier. Plain code, no AI, so a deck can't talk it round."""
import re
from difflib import SequenceMatcher

from .extract import INJECTION, METRICS
from .schema import CONTRADICTED, INDEPENDENT, NOT_PROVEN, SUPPORTED, VERIFIED, Fact, Flag

PART_YEAR = re.compile(r"\bQ[1-4]\b|\bH[12]\b|\b9M\b|\bquarter|\bhalf.year|\bmonth|\btill date\b|\bto date\b|\bso far\b|\bcumulative|\bsince (?:launch|inception)\b|\blifetime\b|\bYTD\b|\blast \d+ (?:days|weeks|months)\b", re.I)
FOREIGN = re.compile(r"\b(?:GmbH|UG|AG|Inc|LLC|Corp|Corporation|B\.?V|S\.?A\.?S|SARL|S\.?r\.?l|Oy|AB|ApS|Pte|Pty|PLC|Ltda)\b\.?", re.I)
TOLERANCE = 0.05  # rounding room between a deck and the accounts

NAMES = {
    "revenue": "Revenue", "arr": "Annual recurring revenue", "mrr": "Monthly recurring revenue",
    "gmv": "Gross order value (GMV)", "profit": "Profit", "funding_raised": "Funding raised", "cash": "Cash in bank",
    "burn": "Monthly burn", "growth": "Growth", "gross_margin": "Gross margin",
    "founder_shareholding": "Founder shareholding", "runway": "Runway", "customers": "Customers",
    "trials": "Trials, demos and pilots", "employees": "Team size", "incorporated": "Year incorporated", "no_debt": "No debt",
    "no_litigation": "No court cases", "ip_owned": "Owns its IP", "compliant": "Filings up to date",
    "dpiit": "DPIIT recognition", "other": "Other claim",
}


class Records:
    def __init__(self, facts):
        self.facts = facts

    def get(self, key, period=None):
        """Independent records win over founder-supplied ones."""
        hits = [f for f in self.facts if f.key == key and (period is None or f.period == period)]
        return min(hits, key=lambda f: f.trust != INDEPENDENT, default=None)

    def total(self, key, period):
        """Add up rows such as long-term and short-term borrowings from one source."""
        first = self.get(key, period)
        if not first:
            return None
        rows = [f for f in self.facts if f.key == key and f.period == period and f.source == first.source and f.trust == first.trust]
        return first.model_copy(update={"value": sum(f.value or 0 for f in rows)})

    def latest(self, key):
        periods = sorted({f.period for f in self.facts if f.key == key and f.period})
        return self.total(key, periods[-1]) if periods else self.get(key)


def match_company(name, facts, pack):
    """Company matcher: decide which registered company this is, and whether the
    records belong to it. Returns (entity, usable facts, flags)."""
    flags, official = [], [f for f in facts if f.trust == INDEPENDENT]
    theirs = [f for f in facts if f.trust != INDEPENDENT]
    first = lambda group, key: next((f.text for f in group if f.key == key and f.text), None)
    id_official, id_founder = first(official, "cin"), first(theirs, "cin")
    legal = first(official, "legal_name") or first(theirs, "legal_name")
    entity = {"brand": name, "legal_name": legal, "company_id": id_official or id_founder, "match": "unconfirmed", "note": ""}
    if id_official and id_founder and id_official.upper() != id_founder.upper():
        flags.append(Flag(severity="blocker", title="Records are for a different company",
                          detail=f"The public records you entered are for {id_official}, but the founder's documents show {id_founder}. The public records were left out until this is cleared up."))
        entity.update(company_id=id_founder, legal_name=first(theirs, "legal_name"), match="conflict",
                      note="Two different company numbers were supplied.")
        return entity, theirs, flags
    if id_official and id_founder:
        entity.update(match="confirmed", note="The company number matches in the public record and the founder's documents.")
    elif entity["company_id"]:
        entity.update(match="partial", note="Company number found in the " + ("public record" if id_official else "founder's documents") + " only.")
    else:
        entity["note"] = "No company number (CIN) was found. Ask the founder for it before relying on any public record."
    if legal and FOREIGN.search(legal) and not entity["company_id"]:
        flags.append(Flag(severity="minor", title="This is a foreign company",
                          detail=f"{legal} isn't an Indian company form. Its figures are checked against the accounts it gave, in its own currency. No public register was searched, so look it up in the company register of its own country."))
    if legal and name:
        a, b = pack.clean_name(name), pack.clean_name(legal)
        if a not in b and b not in a and SequenceMatcher(None, a, b).ratio() < 0.6:
            entity["other_name"] = entity["match"] != "confirmed"
            flags.append(Flag(severity="major", title="Brand and company names differ",
                              detail=f"The brand is {name!r} and the registered company is {legal!r}. It can be fine, but until the founder shows that this company owns the product, its papers prove nothing about the claims."))
    return entity, facts, flags


def doubt_other_company(claims, entity):
    """A match against papers of a company with another name isn't support yet."""
    for c in claims:
        if entity.get("other_name") and c.status == SUPPORTED:
            c.status = NOT_PROVEN
            c.reason += f" But these papers are for {entity['legal_name']}, and nothing shows yet that it is the same company."


def _status(ok, fact):
    if not ok:
        return CONTRADICTED
    return VERIFIED if fact.trust == INDEPENDENT else SUPPORTED


def _close(a, b, tolerance=TOLERANCE):
    return abs(a - b) <= tolerance * max(abs(a), abs(b), 1e-9)


def _sign_misread(read, actual):
    """Would the figure match if its first printed digit were really a currency sign?"""
    for size in (1, 1e3, 1e5, 1e6, 1e7):
        rest = f"{read / size:.10g}"[1:]
        if re.fullmatch(r"\d+(?:\.\d+)?", rest) and float(rest) and _close(float(rest) * size, actual):
            return True
    return False


def _no_size(value):
    """549.12 as a company's sales or money raised: the paper forgot to say lakhs or crores."""
    return 0 < value < 1e5 and (value < 1000 or value != int(value))


def check(claim, rec, claims, pack):
    m, v, cur = claim.metric, claim.value, next((f.currency for f in rec.facts if f.key == "revenue" and f.currency), pack.CURRENCY)

    def show(x):
        return pack.money(x, cur)

    def done(status, reason, *facts):
        claim.status, claim.reason = status, reason
        claim.evidence = [f.where() for f in facts if f]
        return claim

    if v == 0 and claim.unit in ("money", "count"):
        return done(NOT_PROVEN, "The deck says there is none yet. Nothing to prove, but it means the company is still before this step.")

    if m == "trials":
        return done(NOT_PROVEN, "Early interest, not sales. Ask for the names, the last sign-in date of each one, and two or three you can call.")

    if m == "other":
        return done(NOT_PROVEN, "No record we hold covers this. Ask for proof if it matters to the decision.")

    if claim.unit == "money" and claim.currency and claim.currency != cur and m not in ("arr", "mrr", "gmv"):
        return done(NOT_PROVEN, f"Stated in {claim.currency}, while the records are in {'rupees' if cur == 'INR' else cur}. Ask for the {'rupee figure' if cur == 'INR' else 'figure in ' + cur}.")

    if m == "revenue" and PART_YEAR.search(claim.quote):
        return done(NOT_PROVEN, "This covers part of a year, or several years together, so it can't be compared with yearly accounts. Ask for the monthly figures.")

    if m == "revenue":
        if not claim.period:
            return done(NOT_PROVEN, "The deck doesn't say which year this is for, so it can't be matched to the accounts.")
        actual, note = rec.get("revenue", claim.period), ""
        if actual and not _close(v, actual.value):  # a group has two sets of accounts, and the deck may use either
            other_set = next((f for f in rec.facts if f.key == "revenue" and f.period == claim.period and f.basis and actual.basis and f.basis != actual.basis and _close(v, f.value)), None)
            if other_set:
                note = f" These are the {other_set.basis} accounts. The {actual.basis} ones show {show(actual.value)}."
                actual = other_set
        if not actual:
            return done(NOT_PROVEN, f"No accounts for {claim.period} were provided.")
        if _close(v, actual.value):
            return done(_status(True, actual), f"The accounts show {show(actual.value)} for {claim.period}." + note, actual)
        if v and actual.value and any(_close(abs(v / actual.value), x, 0.06) or _close(abs(actual.value / v), x, 0.06) for x in (1e3, 1e5, 1e6, 1e7)):
            return done(NOT_PROVEN, f"The digits match the accounts for {claim.period}, but not the size: {show(v)} against {show(actual.value)}. The accounts are probably in thousands, lakhs or millions and don't say so clearly. Check the unit at the top of the page.", actual)
        if v and _no_size(actual.value):
            return done(NOT_PROVEN, f"The accounts show {actual.value:,.2f} for {claim.period} but don't say if that is rupees, lakhs or crores. Ask for the unit.", actual)
        if claim.picture and v and _sign_misread(v, actual.value):
            return done(NOT_PROVEN, f"Read from a picture as {show(v)}. Without its first digit it matches the accounts ({show(actual.value)}), so the ₹ sign was probably read as a digit. Check the slide.", actual)
        reason = f"The deck says {show(v)}. The accounts show {show(actual.value)} for {claim.period}"
        reason += f", so the deck is {v / actual.value:.1f} times the filed figure." if actual.value > 0 and v / actual.value >= 1.1 else "."
        orders, other = rec.get("gross_orders", claim.period) or rec.get("gross_orders"), rec.get("other_income", claim.period)
        if orders and _close(v, orders.value):
            reason += " The deck figure equals total order value, so it looks like GMV described as revenue."
        elif other and _close(v, actual.value + (other.value or 0), 0.02):
            reason += " The deck figure includes other income, which isn't from customers."
        elif actual.value > 0 and any(_close(v / actual.value, x, 0.02) for x in (10, 100)):
            reason += " The gap is an exact multiple of 10, which suggests a lakh and crore mix-up."
        return done(CONTRADICTED, reason, actual, orders)

    if m in ("arr", "mrr"):
        yearly = v * (12 if m == "mrr" else 1)
        months = [f.value for f in rec.facts if f.key == "gst_monthly_sales" and f.value]
        gst = rec.get("gst_monthly_sales")
        if gst and months and claim.currency == "INR":
            run_rate = sum(months) / len(months) * 12
            if yearly > run_rate * 1.25:
                return done(CONTRADICTED, f"The deck implies {show(yearly)} a year. The monthly sales figure on file works out to {show(run_rate)} a year.", gst)
            return done(_status(True, gst), f"The monthly sales figure on file works out to {show(run_rate)} a year, which fits. Check how much of it is recurring.", gst)
        last = rec.latest("revenue")
        extra = ""
        if last and last.value and claim.currency == cur:
            extra = f" It is {yearly / last.value:.1f} times the revenue filed for {last.period} ({show(last.value)})."
        return done(NOT_PROVEN, "Filed accounts don't show recurring revenue." + extra + " " + pack.ASK["arr"], last)

    if m == "gmv":
        orders = rec.get("gross_orders", claim.period) or rec.get("gross_orders")
        if not orders:
            return done(NOT_PROVEN, "Order value isn't in filed accounts. It is not revenue, so don't value the company on it.")
        ok = _close(v, orders.value)
        return done(_status(ok, orders), f"The records show orders worth {show(orders.value)}." + (" This is not revenue." if ok else ""), orders)

    if m == "growth":
        years = sorted({f.period for f in rec.facts if f.key == "revenue" and f.period})
        base = re.search(r"\b(?:compared (?:with|to)|over|versus|vs\.?|than|against|from|on)\s+(?:the (?:year )?)?(?:FY|20\d\d\s*[-\u2013])", claim.quote, re.I)
        stated = claim.period if not (base and claim.period and len(pack.find_periods(claim.quote)) == 1) else f"FY{int(claim.period[2:]) + 1}"
        target = stated if stated in years else (years[-1] if years else None)
        prior = f"FY{int(target[2:]) - 1}" if target else None
        now, before = (rec.get("revenue", target), rec.get("revenue", prior)) if target else (None, None)
        if not now or not before or not before.value or before.value <= 0:
            return done(NOT_PROVEN, "Two consecutive years of accounts are needed to check growth.")
        actual = (now.value / before.value - 1) * 100
        if "month" in re.sub(r"\b(?:12|twelve)[ -]months?\b", "", claim.quote.lower()) or "mom" in claim.quote.lower().split():
            return done(NOT_PROVEN, pack.ASK["growth_month"])
        if re.search(r"\bquarter|\bQoQ\b", claim.quote, re.I):
            return done(NOT_PROVEN, "This is growth in a quarter, and yearly accounts can't show that. Ask for the quarterly sales.")
        ok = abs(v - actual) <= max(5, abs(actual) * 0.1)
        return done(_status(ok, now), f"The accounts show {actual:.0f}% growth from {prior} to {target}.", now, before)

    if m == "profit":
        actual = rec.get("profit", claim.period) if claim.period else rec.latest("profit")
        if not actual:
            return done(NOT_PROVEN, "No matching profit figure was provided.")
        return done(_status(_close(v, actual.value), actual), f"The accounts show {show(actual.value)} for {actual.period}.", actual)

    if m == "cash":
        actual = rec.latest("cash")
        return done(NOT_PROVEN, (f"The last accounts show {show(actual.value)} at the end of {actual.period}, but cash moves monthly. " if actual else "") + "Ask for the latest bank statement.", actual)

    if m == "runway":
        cash = next((c.value for c in claims if c.metric == "cash" and c.value), None)
        burn = next((c.value for c in claims if c.metric == "burn" and c.value), None)
        if cash and burn:
            months = cash / burn
            if not abs(months - v) <= max(1.5, 0.15 * months):
                return done(CONTRADICTED, f"The deck contradicts itself: {show(cash)} of cash at {show(burn)} a month lasts {months:.0f} months, not {v:.0f}.")
            return done(NOT_PROVEN, f"The deck's own cash and burn figures do give about {months:.0f} months, but neither figure is proven yet.")
        return done(NOT_PROVEN, "Needs cash balance and monthly burn. Ask for bank statements.")

    if m == "funding_raised":
        actual = rec.get("shares_allotted")
        if not actual:
            return done(NOT_PROVEN, pack.ASK["funding_raised"])
        ok = v <= actual.value * (1 + TOLERANCE)
        if not ok and _no_size(actual.value):
            return done(NOT_PROVEN, f"The record shows {actual.value:,.2f} raised but doesn't say if that is rupees, lakhs or crores. Ask for the unit.", actual)
        if not ok and claim.picture and _sign_misread(v, actual.value):
            return done(NOT_PROVEN, f"Read from a picture as {show(v)}. Without its first digit it matches the share records ({show(actual.value)}), so the ₹ sign was probably read as a digit. Check the slide.", actual)
        note = "" if ok else " Part of it may be debt, grants or money not yet received."
        return done(_status(ok, actual), f"Share records show {show(actual.value)} received." + note, actual)

    if m == "founder_shareholding":
        actual = rec.get("founder_shareholding")
        if not actual:
            return done(NOT_PROVEN, pack.ASK["founder_shareholding"])
        return done(_status(abs(v - actual.value) <= 1, actual), f"The shareholding record shows {actual.value:g}%.", actual)

    if m in ("employees", "customers") and claim.period and claim.period != max(c.period for c in claims if c.metric == m and c.period):
        return done(NOT_PROVEN, f"This is the number for {claim.period}. The records on file only show the latest one.")

    if m == "employees":
        pf, payroll = rec.get("epfo_count"), rec.get("payroll_count")
        actual = pf or payroll
        if not actual:
            return done(NOT_PROVEN, pack.ASK["employees"])
        where = "Provident fund records show" if actual is pf else "The payroll record shows"
        if v <= actual.value * 1.2 + 1:
            return done(_status(True, actual), f"{where} {actual.value:.0f} people.", actual)
        return done(NOT_PROVEN, f"{where} {actual.value:.0f} people, well below the claim. Interns, contractors and exempt staff aren't always covered, so ask for the breakdown.", actual)

    if m == "customers":
        actual = rec.get("active_customers")
        if not actual:
            return done(NOT_PROVEN, "Ask for the billing list for the last 3 months, then call a few customers.")
        ok = v <= actual.value * 1.1 + 1
        return done(_status(ok, actual), f"The documents show {actual.value:.0f} active customers." + ("" if ok else " The rest may be free users, pilots or past customers."), actual)

    if m == "incorporated":
        actual = rec.get("incorporation_date")
        year = next((int(w) for w in __import__("re").findall(r"(?:19|20)\d\d", (actual.text or "") if actual else "")), None)
        if not year:
            ids = pack.company_id_facts((rec.get("cin") or Fact(key="cin", source="")).text)
            actual, year = rec.get("cin"), ids.get("year")
        if not year:
            return done(NOT_PROVEN, "No incorporation record was provided.")
        return done(_status(int(v) == year, actual), f"The company record shows {year}.", actual)

    if m == "no_debt":
        charge, loans = rec.get("open_charges"), rec.latest("borrowings")
        if charge and charge.value:
            return done(CONTRADICTED, f"The registry shows open charges (secured loans) of {show(charge.value)}.", charge)
        if loans and loans.value:
            return done(CONTRADICTED, f"The accounts show borrowings of {show(loans.value)} at the end of {loans.period}.", loans)
        if charge:
            return done(VERIFIED, "The registry shows no open charges. Founder loans and unsecured debt wouldn't appear there.", charge)
        return done(_status(True, loans), f"The accounts show no borrowings at the end of {loans.period}.", loans) if loans else done(NOT_PROVEN, pack.ASK["no_debt"])

    if m == "no_litigation":
        cases = rec.get("court_cases")
        if not cases:
            return done(NOT_PROVEN, pack.ASK["no_litigation"])
        return done(_status(not cases.value, cases), f"{cases.value:.0f} open case(s) on record.", cases)

    if m == "ip_owned":
        signed, mark = rec.get("ip_assigned"), rec.get("trademark_owner")
        if signed and (signed.text or "").lower().startswith("n"):
            return done(CONTRADICTED, "The documents say the IP has not been assigned to the company.", signed)
        name = rec.get("legal_name")
        if mark and name and pack.clean_name(mark.text) != pack.clean_name(name.text):
            return done(CONTRADICTED, f"The trademark belongs to {mark.text}, not the company.", mark)
        if signed and (signed.text or "").lower().startswith("y"):
            return done(_status(True, signed), "An IP assignment is on file. Read it to confirm every founder signed.", signed)
        return done(NOT_PROVEN, "Ask for signed IP assignment deeds from every founder and key contractor.")

    if m == "compliant":
        bad = [f for f in pack.red_flags(rec.facts, rec.get) if any(w in f.title for w in ("overdue", "dues", "not active", "FC-GPR"))]
        if bad:
            return done(CONTRADICTED, "Records show a problem: " + "; ".join(f.title.lower() for f in bad) + ".")
        return done(NOT_PROVEN, "No problem found in what was provided, but that isn't a full compliance check. Ask for a CA or CS certificate.")

    if m == "dpiit":
        cert = rec.get("dpiit_number")
        return done(_status(True, cert), f"Certificate {cert.text} was provided.", cert) if cert else done(NOT_PROVEN, "Ask for the DPIIT certificate.")

    return done(NOT_PROVEN, "Ask for proof. No record we hold covers this.")


def cross_checks(facts, claims, pages, pack):
    """Problems that show up only when sources are compared with each other."""
    flags = []
    groups = {}
    for f in facts:
        if f.value is not None and f.key in ("revenue", "profit", "founder_shareholding"):
            groups.setdefault((f.key, f.period), {}).setdefault(f.trust, f)
    for (key, period), by in groups.items():
        if len(by) == 2 and by[INDEPENDENT].basis and by["founder"].basis and by[INDEPENDENT].basis != by["founder"].basis:
            continue  # group accounts against the company's own
        if len(by) == 2 and not _close(by[INDEPENDENT].value, by["founder"].value, 0.02):
            a, b = by["founder"], by[INDEPENDENT]
            show = pack.money if key != "founder_shareholding" else (lambda x: f"{x:g}%")
            flags.append(Flag(severity="blocker", title="Founder's document differs from the official record",
                              detail=f"{NAMES.get(key, key)} {period or ''}: the founder's copy says {show(a.value)}, the official record says {show(b.value)}. Ask why before going further.", source=b.where()))
    by_metric = {}
    for c in claims:
        if c.unit == "money" and c.value and c.metric in ("revenue", "arr", "gmv") and c.metric != "other":
            by_metric.setdefault((c.metric, c.period, c.currency), []).append(c)
    for (metric, period, currency), group in by_metric.items():
        values = sorted({c.value for c in group})
        if len(values) > 1 and not _close(values[0], values[-1]) and (period or metric == "arr"):
            flags.append(Flag(severity="major", title="Deck gives two figures for the same thing",
                              detail=f"{NAMES[metric]} {period or ''}: {pack.money(values[0], currency)} on page {next(c.page for c in group if c.value == values[0])} and {pack.money(values[-1], currency)} on page {next(c.page for c in group if c.value == values[-1])}."))
    for p in pages:
        hit = INJECTION.search(p.text)
        if hit:
            flags.append(Flag(severity="major", title="Text aimed at AI reviewers",
                              detail=f"{p.file}, page {p.number} contains {hit.group(0)[:80]!r}. It had no effect here, but ask why it's there.", source=p.file))
    return flags
