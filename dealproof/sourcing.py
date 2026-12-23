"""Sourcing agent: reads startup lists (Tracxn, Crunchbase, your own Excel) into one
clean table. Exports stay in your private database and never go to GitHub."""
import csv
import io
import re
from datetime import date, datetime

from . import sectors

NUMBERS = ("revenue", "prev_revenue", "profit", "cash", "burn", "debt", "funding", "last_round", "ask", "valuation")
COUNTS = ("employees", "prev_employees", "competitors", "founded")
TEXTS = ("name", "website", "about", "sector", "subsector", "city", "stage", "last_round_date", "founders", "investors")

# Column wording, checked in order. The first pattern that fits a column wins.
COLUMNS = [
    ("name", r"^(?:company|startup|organi[sz]ation)(?: name)?$|^name$"),
    ("website", r"website|domain|^url$"),
    ("about", r"overview|description|about|what (?:it|they) do"),
    ("prev_employees", r"(?:previous|last year|year ago).*(?:employee|team)"),
    ("employees", r"employee|headcount|team size"),
    ("founded", r"founded|founding year|incorporat"),
    ("city", r"\bcity\b|headquarter|^location$"),
    ("stage", r"stage|series"),
    ("subsector", r"sub.?sector|business model|vertical"),
    ("sector", r"sector|industry|categor"),
    ("last_round_date", r"(?:latest|last).*(?:fund|round).*date|(?:latest|last) funded$"),
    ("last_round", r"(?:latest|last).*(?:fund|round).*(?:amount|size|\(|usd|inr)|(?:latest|last) (?:round|funding)$"),
    ("funding", r"total (?:equity )?(?:funding|raised)|funding (?:total|amount)|total raised"),
    ("valuation", r"valuation|valued"),
    ("prev_revenue", r"(?:previous|prior|last year).*(?:revenue|sales)|revenue.*(?:previous|prior)"),
    ("revenue", r"revenue|sales|turnover"),
    ("profit", r"net profit|profit|\bpat\b"),
    ("debt", r"\bdebt|borrowing|loans?$"),
    ("cash", r"\bcash\b"),
    ("burn", r"\bburn\b"),
    ("ask", r"\bask\b|raising|seeking"),
    ("competitors", r"competitor"),
    ("founders", r"founder|key people"),
    ("investors", r"investor"),
]


class BadFile(ValueError):
    pass


def rows_from(filename, data):
    """First table in a CSV or Excel file as a list of rows."""
    if filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        try:
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as exc:
            raise BadFile("That Excel file couldn't be opened. Save it again as .xlsx or .csv.") from exc
        best = []
        for sheet in book.worksheets:
            try:
                rows = [list(r) for r in sheet.iter_rows(values_only=True, max_row=5200)]
            except Exception as exc:
                raise BadFile("That Excel file is damaged. Save it again as .xlsx or .csv.") from exc
            if header_row(rows) is not None and len(rows) > len(best):
                best = rows
        return best
    if filename.lower().endswith(".csv"):
        try:
            return list(csv.reader(io.StringIO(data.decode("utf-8-sig", "replace").replace("\x00", ""), newline="")))
        except csv.Error as exc:
            raise BadFile("That CSV file is damaged. Save it again from Excel, or use .xlsx.") from exc
    raise BadFile("Use an Excel (.xlsx) or CSV file.")


def match(title):
    t = re.sub(r"\s+", " ", str(title or "").strip().lower())
    return next((field for field, pattern in COLUMNS if t and re.search(pattern, t)), None)


def header_row(rows):
    for i, row in enumerate(rows[:30]):
        found = {match(c) for c in row} - {None}
        if "name" in found and len(found) >= 3:
            return i
    return None


def number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value or "").strip()
    m = re.search(r"\(?-?\d[\d,]*(?:\.\d+)?", text)
    if not m:
        return None
    n = float(re.sub(r"[(,]", "", m[0]))
    scale = re.match(r"\s*(cr(?:ore)?s?|lakhs?|lacs?|l|mn?|million|bn?|billion|k)\b", text[m.end():], re.I)
    if scale:
        n *= {"c": 1e7, "l": 1e5, "m": 1e6, "b": 1e9, "k": 1e3}[scale[1][0].lower()]
    return -n if m[0].startswith("(") else n


def day(value):
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    text = str(value or "").strip()
    for form in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%b %d, %Y", "%d %b %Y", "%b %Y", "%B %Y", "%Y-%m", "%Y"):
        try:
            return datetime.strptime(text, form).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""


def read(filename, data, usd_inr=None):
    """Returns (startups, notes). Dollar columns need the rate you want to use."""
    rows = rows_from(filename, data)
    top = header_row(rows)
    if top is None:
        raise BadFile("No table was found. The file needs a heading row with Company Name and at least two more columns.")
    header, used = [], set()
    for cell in rows[top]:
        field = match(cell)
        header.append((None if field in used else field, str(cell or "")))
        used.add(field)
    dollars = [f for f, title in header if f in NUMBERS and re.search(r"usd|\$", title, re.I)]
    if dollars and not usd_inr:
        raise BadFile("Some amounts are in dollars. Enter today's rupees per dollar and upload again.")
    out, seen, notes = [], set(), []
    for row in rows[top + 1:]:
        item = {}
        for (field, title), value in zip(header, row):
            if field is None or value in (None, "", "-", "NA", "N/A"):
                continue
            if field in NUMBERS:
                n = number(value)
                if n is not None:
                    in_dollars = field in dollars or "$" in str(value)
                    if in_dollars and not usd_inr:
                        raise BadFile("Some amounts are in dollars. Enter today's rupees per dollar and upload again.")
                    unit = re.search(r"\bin\s+(crores?|lakhs?|mn|millions?)\b|\((?:₹|inr|rs\.?|usd|\$)?\s*(cr|crores?|lakhs?|mn|millions?)\)", title, re.I)
                    if unit and isinstance(value, (int, float)):
                        n *= {"c": 1e7, "l": 1e5, "m": 1e6}[(unit[1] or unit[2])[0].lower()]
                    item[field] = n * (usd_inr if in_dollars else 1)
            elif field in COUNTS:
                n = number(value)
                if n is not None:
                    item[field] = int(n)
            elif field == "last_round_date":
                item[field] = day(value)
            else:
                item[field] = re.sub(r"\s+", " ", str(value)).strip()[:600]
        name = item.get("name", "")
        if not name or key_of(name) in seen:
            continue
        seen.add(key_of(name))
        out.append(tidy(item))
        if len(out) >= 5000:
            notes.append("Only the first 5,000 startups were read.")
            break
    if not out:
        raise BadFile("The table has headings but no startups under them.")
    missing = [f for f in ("revenue", "funding", "about") if f not in used]
    if missing:
        notes.append("No column was found for: " + ", ".join(m.replace("about", "description") for m in missing) + ". Scores will be less certain.")
    return out, notes


def key_of(name):
    words = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower()).split()
    return " ".join(w for w in words if w not in {"private", "pvt", "limited", "ltd", "llp", "inc"})[:120]


def tidy(item):
    """Put every startup on the sector map, whatever the source called its sector."""
    given = (item.get("sector", ""), item.get("subsector", ""))
    if not (sectors.exists(*given) and given[1]):
        text = " ".join([item.get("about", ""), *given])
        found = sectors.classify(text, item.get("name", ""))
        item["sector"], item["subsector"] = found if found[0] else ("Other", "Other")
    return item
