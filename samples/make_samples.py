"""Makes the demo startup. Everything here is invented: no real company is described."""
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent / "demo"
FONT = next((p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf",
                         "/System/Library/Fonts/Supplemental/Arial Unicode.ttf") if Path(p).exists()), None)
if FONT:
    pdfmetrics.registerFont(TTFont("Body", FONT))
BODY = "Body" if FONT else "Helvetica"

DECK = [
    ("Bahikhata Cloud", ["Accounting software for wholesale traders", "Seed to Series A discussion deck"]),
    ("The problem", ["Wholesale traders still run credit sales on paper.", "Payments arrive late because nobody tracks who owes what."]),
    ("What we do", ["We sync orders, credit and GST invoices in one app.", "Traders pay a monthly subscription per warehouse."]),
    ("Traction", ["Revenue of ₹4.8 Cr in FY2026, up from ₹1.6 Cr in FY2025", "ARR of ₹6.2 Cr today",
                  "410 paying customers across 9 states", "Grew 200% YoY"]),
    ("Team and company", ["Incorporated in 2021", "A 46 member team in Pune", "Founders hold 78% of the company",
                          "DPIIT-recognised startup", "We own all our IP"]),
    ("Financial position", ["Debt free", "Cash in bank of ₹1.5 Cr", "Monthly burn of ₹25 lakh", "18 months of runway",
                            "No pending litigation", "Raised ₹3.2 Cr so far from angels"]),
    ("The ask", ["Raising ₹20 Cr for product and sales", "Target revenue of ₹15 Cr in FY2027"]),
]
ACCOUNTS = ["Bahikhata Cloud Technologies Private Limited", "CIN: U72900PN2021PTC200417",
            "Statement of profit and loss (amounts in ₹ lakhs)", "",
            "Particulars    Note No.    FY2026    FY2025",
            "Revenue from operations    12    292.40    158.10", "Other income    13    6.10    2.30",
            "Profit/(Loss) for the year    (184.20)    (96.70)", "",
            "Balance sheet extract", "Long-term borrowings    4    60.00    0.00",
            "Short-term borrowings    7    25.00    10.00", "Cash and cash equivalents    9    148.00    212.00"]
OTHER = ["Bahikhata Cloud Technologies Private Limited", "Diligence questionnaire, answered by the founders", "",
         "Name of the company: Bahikhata Cloud Technologies Private Limited", "Date of incorporation: 2021-07-14",
         "Founders' shareholding: 71.5%", "Total shareholding: 100%", "Amount raised by share allotment: ₹3.2 Cr",
         "Average monthly taxable value: ₹28 lakh", "Active paying customers: 268", "Total order value: ₹4.8 Cr",
         "Foreign investment received: ₹60 lakh", "FC-GPR filed: No", "IP assigned to the company: Yes",
         "DPIIT certificate number: SAMPLE-0001"]
TERMS = ["Bahikhata Cloud Technologies Private Limited: non-binding term sheet", "",
         "1. Investment amount: ₹8 Cr for Series A compulsorily convertible preference shares (CCPS).",
         "2. Valuation: pre-money of ₹40 Cr and post-money of ₹50 Cr.",
         "3. The investor will hold 20% of the company on a fully diluted basis.",
         "4. An ESOP pool of 10% will be created before closing.",
         "5. Liquidation preference: 2x participating.",
         "6. Anti-dilution protection on a full ratchet basis.",
         "7. Exclusivity for 120 days from signing.",
         "8. The board of directors will have three seats, one for the investor.",
         "9. Founder shares vest over 4 years with a 1 year cliff.",
         "10. The investor has pro-rata rights in later rounds.",
         "11. The founders shall be personally liable for breach of warranties."]
ROOT_TERMS_DOC = """TERM SHEET. The Investment Amount is INR 10 crore. The pre-money valuation is INR 40 crore
and the post-money valuation is INR 50 crore. The Investor shall own 20% of the share capital on a fully
diluted basis. Securities: Series Seed CCPS. Liquidation Preference: one (1) times the investment amount,
non-participating. Anti-dilution: broad-based weighted average. Founders' shares shall vest over 48 months.
An ESOP pool of 12% of the fully diluted capital sits in the pre-money. The Board of Directors shall have
three members. Reserved Matters are listed in Annexure A. The Investor has a pre-emptive right in later
rounds. Information Rights include monthly MIS. Founders are subject to a lock-in and a right of first
refusal. Drag-along applies after five years. Exclusivity: 45 days from signing."""
LOOKUPS = {"legal_name": "Bahikhata Cloud Technologies Private Limited", "cin": "U72900PN2021PTC200417",
           "company_status": "Active", "incorporation_date": "2021-07-14", "last_balance_sheet": "2026-03-31",
           "open_charges": "85 lakh", "disqualified_directors": "0", "gst_status": "Active",
           "gst_legal_name": "Bahikhata Cloud Technologies Private Limited", "epfo_count": "29", "court_cases": "0",
           "trademark_owner": "Bahikhata Cloud Technologies Private Limited"}


def deck(path):
    w, h = landscape(A4)
    c = canvas.Canvas(str(path), pagesize=(w, h))
    for title, lines in DECK:
        c.setFillColor(HexColor("#17324D")); c.rect(0, h - 90, w, 90, fill=1, stroke=0)
        c.setFillColor(HexColor("#FFFFFF")); c.setFont(BODY, 26); c.drawString(48, h - 56, title)
        c.setFillColor(HexColor("#1B1B1B")); c.setFont(BODY, 18)
        for i, line in enumerate(lines):
            c.drawString(48, h - 150 - i * 40, line)
        c.setFillColor(HexColor("#8A4B00")); c.setFont(BODY, 10)
        c.drawString(48, 24, "Invented sample for testing. Not a real company.")
        c.showPage()
    c.save()


def document(path, lines):
    w, h = A4
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont(BODY, 11)
    for i, line in enumerate(lines):
        for x, part in zip((48, 280, 350, 440), [p for p in line.split("    ") if p.strip()] if "    " in line else [line]):
            c.drawString(x, h - 60 - i * 22, part.strip())
    c.setFont(BODY, 9); c.drawString(48, 30, "Invented sample for testing. Not a real company.")
    c.save()


def main():
    OUT.mkdir(exist_ok=True)
    deck(OUT / "sample-deck.pdf")
    document(OUT / "sample-accounts.pdf", ACCOUNTS)
    document(OUT / "sample-questionnaire.pdf", OTHER)
    document(OUT / "sample-term-sheet.pdf", TERMS)


if __name__ == "__main__":
    main()
