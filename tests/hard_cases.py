"""Decks and papers laid out the way real ones are. Every company is invented.
Each case: name, deck text, papers, and what must come out for each claim. "-" means it must not be called contradicted."""

IND = "Name of the company: {} Private Limited\n"
CASES = [
    ("Schedule III in thousands, with notes and US-style dates", "Kiran Cold", [
        "Cold rooms for mandis", "Revenue (FY26): INR 6.8 Crores", "FY 2024-25 revenue of ₹2.01 Cr", "Debt free since day one", "Team of 24"],
     [IND.format("Kiran Cold Chain") + "Statement of Profit and Loss for the year ended March 31, 2026\n(All amounts are in ₹ Thousands, unless otherwise stated)\nParticulars Note No. March 31, 2026 March 31, 2025\nI Revenue from operations 20 41,234.56 20,100.10\nII Other income 21 310.00 120.00\nIII Total income (I + II) 41,544.56 20,220.10\nIX Profit/(Loss) for the period (5,500.20) (9,000.00)",
      IND.format("Kiran Cold Chain") + "Balance Sheet as at March 31, 2026\n(All amounts are in ₹ Thousands, unless otherwise stated)\nParticulars Note No. March 31, 2026 March 31, 2025\n(a) Long-term borrowings 4 8,500.00 4,000.00\n(b) Short term borrowings 7 - 1,200.00\nCash and cash equivalents 15 3,100.00 900.00"],
     {"revenue FY2026": "contradicted", "revenue FY2025": "supported", "no_debt": "contradicted", "employees": "-"}),
    ("Tally export", "Madhu Foods", ["Jaggery snacks", "FY26 turnover ₹4.12 Cr", "No external borrowings"],
     ["Madhu Foods Private Limited\nProfit & Loss A/c\n1-Apr-2025 to 31-Mar-2026\nParticulars 1-Apr-2025 to 31-Mar-2026\nSales Accounts 4,12,34,567.00\nDirect Expenses 2,10,00,000.00\nNett Loss 55,00,200.00",
      "Madhu Foods Private Limited\nBalance Sheet\n1-Apr-2025 to 31-Mar-2026\nLiabilities as at 31-Mar-2026\nCapital Account 1,00,000.00\nLoans (Liability) 85,00,000.00\nSecured Loans 60,00,000.00\nUnsecured Loans 25,00,000.00"],
     {"revenue FY2026": "supported", "no_debt": "contradicted"}),
    ("Monthly, quarterly and run-rate figures are never compared with a year", "Bazaar Bolt", [
        "Quick commerce for hardware shops", "Q4 FY26 revenue: ₹1.6 Cr", "Monthly revenue of ₹42 lakh", "H1 FY26 revenue ₹1.9 Cr", "Revenue till date: ₹9 Cr", "Annualised revenue run rate ₹5.2 Cr", "Revenue target for FY27: ₹12 Cr", "Raising ₹8 Cr"],
     [IND.format("Bazaar Bolt") + "Statement of Profit and Loss (₹ in Lakhs)\nParticulars 31.03.2026 31.03.2025\nRevenue from Operations 412.35 201.00"],
     {"revenue": "-", "revenue FY2026": "-", "arr": "-"}),
    ("A lender talking about its product is not talking about its own debt", "Udhaar Path", [
        "Zero paperwork loans for shopkeepers", "No loan rejected without a reason", "Loans disbursed: ₹40 Cr", "Net interest revenue of ₹3.1 Cr in FY26", "GNPA 1.8%"],
     [IND.format("Udhaar Path Fintech") + "(Rs. in lakhs)\nParticulars FY 2025-26 FY 2024-25\nRevenue from operations 310.00 120.00\nBorrowings 1,850.00 700.00"],
     {"revenue FY2026": "supported", "no_debt": None}),
    ("Growth told as from and to", "Ghar Shiksha", ["Home tutors", "Revenue grew from ₹2.0 Cr in FY25 to ₹6.1 Cr in FY26", "3x YoY"],
     [IND.format("Ghar Shiksha Edtech") + "(Amount in Rs.)\nParticulars Year ended 31 March 2026 Year ended 31 March 2025\nRevenue from operations 4,11,80,000 2,01,00,000"],
     {"revenue FY2025": "supported", "revenue FY2026": "contradicted", "growth": "contradicted"}),
    ("Accounts in hundreds, as small companies file them", "Suti Loom", ["Handloom marketplace", "₹84 lakh revenue in FY26", "Founders own 80%"],
     [IND.format("Suti Loom") + "(₹ in Hundreds)\nParticulars Note 31st March, 2026 31st March, 2025\nRevenue from operations 12 84,120.00 40,900.00",
      "Shareholding of Suti Loom Private Limited as on 31.03.2026\nName of shareholder No. of shares % of holding\nAsha Rao (Founder) 40,000 40.00%\nVikram Sen (Founder) 24,000 24.00%\nSeed Fund I 30,000 30.00%\nESOP pool 6,000 6.00%\nTotal 1,00,000 100.00%"],
     {"revenue FY2026": "supported", "founder_shareholding": "contradicted"}),
    ("GST returns against monthly recurring revenue", "Pulse HR", ["HR software", "MRR ₹58 lakh", "210 paying customers", "Team size: 32"],
     ["GSTR-3B\nLegal name of the registered person: Pulse HR Software Private Limited\nPeriod March 2026\n3.1 Details of Outward supplies\nNature of Supplies Total Taxable value Integrated tax\n(a) Outward taxable supplies (other than zero rated, nil rated and exempted) 35,20,000.00 6,33,600.00",
      "Pulse HR Software Private Limited\nTotal number of customers invoiced in March 2026: 143\nTotal employees as per ECR (EPFO) March 2026: 18"],
     {"mrr": "contradicted", "customers": "contradicted", "employees": "-"}),
    ("GMV sold as revenue, in millions", "Mandi Kart", ["B2B vegetables", "Revenue INR 240 Mn (FY26)", "Take rate 12%"],
     [IND.format("Mandi Kart") + "(INR in million)\nParticulars FY26 FY25\nRevenue from operations 28.80 14.10\nGross merchandise value 240.00 118.00"],
     {"revenue FY2026": "contradicted"}),
    ("An honest company must not be accused of anything", "Saaf Pani", ["Water purifiers on rent", "Revenue ₹4.1 Cr in FY26, ₹2 Cr in FY25", "Grew 105% YoY", "1,300+ customers", "No debt", "Incorporated in 2021", "Founders hold 71%", "Team of 18", "Cash in bank ₹3.1 Cr", "Runway of 14 months", "Raised ₹5 Cr so far"],
     [IND.format("Saaf Pani") + "Date of Incorporation 14/06/2021\n(Rs. in Lakhs)\nParticulars 31-03-2026 31-03-2025\nRevenue from operations 412.00 201.00\nLong-term borrowings Nil Nil\nShort-term borrowings - -\nCash and cash equivalents 310.00 120.00",
      "Saaf Pani Private Limited\nActive customers: 1,310\nPromoter shareholding: 71.02%\nEmployees on payroll: 18"],
     {"revenue FY2026": "supported", "revenue FY2025": "supported", "growth": "supported", "customers": "supported", "no_debt": "supported", "incorporated": "supported", "founder_shareholding": "supported", "employees": "supported", "cash": "-", "runway": "-", "funding_raised": "-"}),
    ("US company, own currency and calendar years", "Ledgerly", ["AI bookkeeping for restaurants", "$2.4M revenue in 2025", "2024 revenue: $560K", "No debt", "85 customers", "Founded in 2021 in Austin"],
     ["LEDGERLY, INC.\nConsolidated Statements of Operations\nYear Ended December 31,\n2025 2024\nTotal revenue $ 1,204,332 $ 560,221\nOperating expenses 2,310,000 1,400,100\nNet loss $ (1,105,668) $ (839,879)",
      "LEDGERLY, INC.\nConsolidated Balance Sheets\nDecember 31,\n2025 2024\nCash and cash equivalents $ 2,100,450 $ 310,220\nTerm loan 450,000 -\nConvertible notes payable 250,000 250,000\nTotal liabilities 910,000 402,000", "Ledgerly, Inc.\nActive customers: 61"],
     {"revenue FY2025": "contradicted", "revenue FY2024": "supported", "no_debt": "contradicted", "customers": "contradicted"}),
    ("UK company in thousands of pounds", "Thamesware", ["Payroll for care homes", "Turnover of £3.1m in the year to March 2026", "Growing 80% year on year", "Debt free"],
     ["Thamesware Limited\nRegistered number: 12345678 (England and Wales)\nProfit and loss account for the year ended 31 March 2026\n2026 2025\n£'000 £'000\nTurnover 3,085 1,720\nCost of sales (1,200) (800)\nLoss for the financial year (410) (650)",
      "Thamesware Limited\nBalance sheet as at 31 March 2026\n2026 2025\n£'000 £'000\nCash at bank and in hand 640 220\nBank loans and overdrafts 300 -"],
     {"revenue FY2026": "supported", "growth": "supported", "no_debt": "contradicted"}),
    ("Euro company, honest", "Kranich", ["Battery testing", "Revenue 2025: €1.2M", "€0.7M in 2024 revenue", "No loans"],
     ["Kranich GmbH\nIncome statement 2025\n(in EUR)\n2025 2024\nRevenue 1,198,000 702,000\nNet loss (90,000) (310,000)", "Kranich GmbH\nBalance sheet at 31 December 2025 (in EUR)\n2025 2024\nBank loans 0 0\nCash 510,000 220,000"],
     {"revenue FY2025": "supported", "revenue FY2024": "supported", "no_debt": "supported"}),
]


def run(cases=CASES):
    from dealproof import pipeline
    out = []
    for title, name, deck, papers, want in cases:
        files = [{"name": "deck.txt", "data": "\n".join(deck).encode(), "role": "deck"}] + [{"name": f"paper{i}.txt", "data": p.encode(), "role": "document"} for i, p in enumerate(papers, 1)]
        r = pipeline.run(name, files)
        for key, status in want.items():
            metric, _, period = key.partition(" ")
            got = [c for c in r["claims"] if c["metric"] == metric and (not period or c["period"] == period)]
            if status == "-":
                ok = not any(c["status"] == "contradicted" for c in got)
            elif status is None:
                ok = not got
            else:
                ok = bool(got) and all(c["status"] == status for c in got)
            out.append((ok, title, key, status, [(c["status"], c["value"], c["quote"][:50], c["reason"][:110]) for c in got]))
        strays = [c for c in r["claims"] if c["status"] == "contradicted" and want.get(f"{c['metric']} {c['period']}", want.get(c["metric"])) != "contradicted"]
        out.append((not strays, title, "no other accusation", "", [(c["metric"], c["value"], c["reason"][:110]) for c in strays]))
    return out


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    rows = run()
    for ok, title, key, want, got in rows:
        if not ok:
            print(f"MISS {title} | {key} wanted {want or 'none'} | {got}")
    print(f"{sum(r[0] for r in rows)} of {len(rows)} right")
