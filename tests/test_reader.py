"""The small offline reader, and the wider record reader."""
from dealproof import extract, reader, verify
from dealproof.packs import india
from dealproof.schema import Page


def found(line):
    page = Page(file="deck.txt", number=1, text=line)
    return {c.metric: c.value for c in extract.own_claims(extract.claims_by_rules([page], india), [page], "Zorvo")}


def test_it_reads_wording_no_rule_lists():
    assert found("Our books report ₹4.2 Cr in FY26 from selling to clinics")["revenue"] == 4.2e7
    assert found("The seed investors have parked ₹3 Cr with us") == {"funding_raised": 3e7}
    assert found("Nobody has taken us to court") == {"no_litigation": 1}
    assert found("Not a rupee owed to any bank") == {"no_debt": 1}
    assert found("The entity came into existence in 2020") == {"incorporated": 2020}


def test_look_alikes_are_left_alone():
    for line in ("Website traffic grew 118% over last year", "No collateral loans for farmers", "We settle disputes for banks", "We surveyed 310 customers", "GST registered in 2019",
                 "Raising ₹5 Cr for 12% equity", "3 court cases pending", "Loan from bank: ₹40 lakh", "ESOP pool 10%", "Product launched in 2022", "₹20 lakh grant from the government"):
        assert not set(found(line)) & set(extract._NEEDS), line


def test_a_financial_year_is_never_a_number_of_customers():
    assert "customers" not in found("Customers paid us ₹85 lakh in FY 2024-25")


def test_growth_named_by_its_starting_year():
    facts = [f for f in extract.facts_by_rules([Page(file="a", number=1, role="document", text="(Rs in lakhs)\nParticulars 31 March 2026 31 March 2025\nRevenue from operations 150.00 100.00")], india)]
    for line, status in (("Revenue jumped 50% compared with FY25", "supported"), ("Revenue climbed 90% in twelve months", "contradicted"), ("Revenue grew 20% in 3 months", "not_proven")):
        claims = extract.claims_by_rules([Page(file="d", number=1, text=line)], india)
        growth = next(c for c in claims if c.metric == "growth")
        assert verify.check(growth, verify.Records(facts), claims, india).status == status, line


def test_papers_in_other_layouts():
    text = """Alpha Foods Pvt Ltd | (Rs in lakhs)
Head | Year to 31-03-2026 | Year to 31-03-2025
Gross receipts from customers | 412.50 | 201.25
Position as at 31 March 2026
Loans from banks and NBFCs | 35.00
Litigation: none as on 31 March 2026
Money received against equity shares | 150.75
The company was incorporated in 2021."""
    rec = verify.Records(extract.facts_by_rules([Page(file="a", number=1, role="document", text=text)], india))
    assert rec.get("revenue", "FY2026").value == 412.5e5 and rec.get("revenue", "FY2025").value == 201.25e5
    assert rec.latest("borrowings").value == 35e5 and rec.get("court_cases").value == 0 and rec.get("shares_allotted").value == 150.75e5


def test_the_weights_match_the_words():
    labels, bias, _, weights, size = reader.load()
    assert size == reader.SIZE and len(weights) == size * len(labels) and len(bias) == len(labels)


def test_papers_written_as_sentences_and_answers():
    text = """CERTIFICATE. All amounts are in Rs lakhs.
2. Sales for the year ended 31 March 2026 were 412.50, compared with 201.25 for the year ended 31 March 2025.
3. As per the billing register, 318 customers were paying for the service in March 2026.
Q. How much do you owe lenders today?
A. 35.00
There are two cases pending against the company.
The two founders own 64% between them; others own 36%.
Trade receivables 88.20. Employees: 45"""
    rec = verify.Records(extract.facts_by_rules([Page(file="a", number=1, role="document", text=text)], india))
    assert rec.get("revenue", "FY2026").value == 412.5e5 and rec.get("revenue", "FY2025").value == 201.25e5
    assert rec.latest("borrowings").value == 35e5 and rec.get("active_customers").value == 318
    assert rec.get("court_cases").value == 2 and rec.get("founder_shareholding").value == 64


def test_a_loan_is_never_taken_for_a_note_number():
    text = "(Rs in lakhs)\nSales  31 March 2026  31 March 2025\nTurnover  400.00  200.00\nBalance sheet as at 31 March 2026\nUnsecured loans from banks  8.40  0.00"
    assert verify.Records(extract.facts_by_rules([Page(file="a", number=1, role="document", text=text)], india)).latest("borrowings").value == 8.4e5


def slide(draw):
    import io
    from reportlab.pdfgen import canvas
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=(960, 540))
    draw(page)
    page.showPage(), page.save()
    from dealproof import ingest
    return ingest.read("deck.pdf", out.getvalue(), "deck", "founder")[0][0].text


def test_cards_are_read_one_by_one_and_wrapped_lines_are_joined():
    def draw(c):
        for x, lines in ((150, ["Funding to date", "amounts to Rs.", "291.4 lakhs"]), (400, ["We became a", "company in", "2017"]), (650, ["Our founders", "hold 61% of", "total shares"])):
            c.setFont("Helvetica-Bold", 18)
            for i, line in enumerate(lines):
                c.drawCentredString(x, 340 - 23 * i, line)
    text = slide(draw)
    assert "Funding to date amounts to Rs. 291.4 lakhs" in text and "We became a company in 2017" in text and "Our founders hold 61% of total shares" in text


def test_a_table_on_a_slide_stays_a_table():
    def draw(c):
        c.setFont("Helvetica", 16)
        for i, row in enumerate((("Particulars", "FY25", "FY26"), ("Revenue", "Rs 2.0 Cr", "Rs 4.1 Cr"), ("Gross margin", "31%", "38%"))):
            for x, cell in zip((80, 380, 640), row):
                c.drawString(x, 340 - 30 * i, cell)
    assert "Revenue  Rs 2.0 Cr  Rs 4.1 Cr" in slide(draw)


def test_a_comment_after_the_fact_changes_nothing():
    assert found("Funding received: ₹2.4 Cr – the runway just extended.")["funding_raised"] == 2.4e7
    assert found("A solid 40% jump from the prior year, thanks to the team.")["growth"] == 40
    assert "growth" not in found("Our carbon footprint lowered by 15% YoY.")
    assert not set(found("Another startup has 2,450 paying users.")) & set(extract._NEEDS)


def told(text, deck):
    record, page = Page(file="r.txt", number=1, role="document", text=text), Page(file="deck.txt", number=1, text=deck)
    claims = extract.own_claims(extract.claims_by_rules([page], india), [page], "Studio 3")
    records = verify.Records(extract.facts_by_rules([record], india)) if hasattr(verify, "Records") else None
    return {c.metric: verify.check(c, records, claims, india).status for c in claims}


def test_sales_told_in_a_sentence():
    text = "Note\nStudio 3 Private Limited delivered 605.00 sales for the year to 31 March 2026, an increase from 460.57.\nAll figures are in Rs lakhs."
    facts = {f.period: f.value for f in extract.facts_by_rules([Page(file="r", number=1, role="document", text=text)], india) if f.key == "revenue"}
    assert {k: round(v) for k, v in facts.items()} == {"FY2026": 60500000, "FY2025": 46057000}


def test_a_paper_that_forgets_the_unit_accuses_nobody():
    text = "Report\nSales were 605.00 for the year to 31 March 2026, up from 460.57.\nEquity raised amounts to 549.12."
    got = told(text, "Capital raised to date equals ₹5.49 crore.\nRevenue of ₹6.05 Cr in FY26")
    assert got == {"funding_raised": "not_proven", "revenue": "not_proven"}


def test_growth_in_a_quarter_is_not_compared_with_years():
    text = "All figures in Rs lakhs\nSales were 605.00 for the year to 31 March 2026, up from 460.57."
    assert told(text, "Sales growth: 20% QoQ").get("growth", "not_proven") == "not_proven"


def test_a_founders_earlier_company_and_targets_are_left_alone():
    assert not found("Founder's prior venture raised Rs 500 lakh in seed round.")
    assert "growth" not in found("Zorvo targets 25% YoY growth in sales for FY2027.")
