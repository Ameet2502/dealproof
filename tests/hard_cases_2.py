"""A second set, written after the reader was finished and first run without changes. Mostly honest decks that can fool a checker."""
IND = "Name of the company: {} Private Limited\n(₹ in lakhs)\nParticulars FY 2025-26 FY 2024-25\n"
CASES = [
    ("Estimates marked with E or P", "Tez Tiles", ["Tile sourcing", "FY26E revenue ₹9 Cr", "FY27P revenue ₹21 Cr", "Revenue FY25 ₹2 Cr", "FY26 (est.) turnover: ₹9 Cr"],
     [IND.format("Tez Tiles") + "Revenue from operations 412.00 200.00"], {"revenue FY2025": "supported", "revenue FY2026": "-"}),
    ("A forecast table", "Boond", ["Water ATMs", "  FY25  FY26  FY27E  FY28E", "Revenue (₹ Cr)  2.0  4.1  9.5  22", "Customers  300  640  1500  4000"],
     [IND.format("Boond Water") + "Revenue from operations 410.00 201.00", "Boond Water Private Limited\nActive customers: 652"], {"revenue FY2025": "supported", "revenue FY2026": "supported", "customers": "-"}),
    ("Competitors and the market", "Chalo Fit", ["Gym software", "Our revenue: ₹1.2 Cr in FY26", "Competitor Fitso clocked revenue of ₹300 Cr in FY26", "Indian fitness industry revenue ₹21,000 Cr in FY26, growing 18% YoY", "Cult has 5,00,000 customers"],
     [IND.format("Chalo Fit") + "Revenue from operations 121.00 60.00", "Chalo Fit Private Limited\nActive customers: 90"], {"revenue": "-", "customers": "-", "growth": "-"}),
    ("What founders did before", "Nivaas", ["Rental homes", "Asha: ex-OYO, scaled revenue from ₹10 Cr to ₹400 Cr", "Vikram led a team of 200 at Flipkart", "Previously raised ₹50 Cr at his last startup", "Revenue ₹80 lakh in FY26"],
     [IND.format("Nivaas") + "Revenue from operations 80.40 12.00", "Nivaas Private Limited\nEmployees on payroll: 9"], {"revenue FY2026": "supported", "employees": "-", "funding_raised": "-"}),
    ("A customer's results", "Dukaan Dost", ["Marketing for shops", "Sharma Stores grew revenue 40% in 3 months with us", "Our FY26 revenue was ₹3 Cr", "Case study: Gupta Sweets doubled its revenue to ₹2 Cr"],
     [IND.format("Dukaan Dost") + "Revenue from operations 299.00 150.00"], {"revenue FY2026": "supported", "growth": "-"}),
    ("GST counted as revenue", "Loha", ["Steel trading", "FY26 revenue ₹11.8 Cr"], [IND.format("Loha Trading") + "Revenue from operations 1,000.00 640.00"], {"revenue FY2026": "contradicted"}),
    ("Calendar year in an Indian deck", "Patang", ["Kids shows", "CY2025 revenue ₹3.4 Cr", "Revenue in 2025: ₹3.4 Cr"], [IND.format("Patang Media") + "Revenue from operations 412.00 201.00"], {"revenue": "-", "revenue FY2025": "-"}),
    ("Users are not customers", "Gapshap", ["Voice social app", "2 million downloads", "48,000 monthly active users", "310 paying customers"], ["Gapshap Private Limited\nActive paying customers: 312"], {"customers": "supported"}),
    ("Consolidated and standalone in one file", "Rasoi", ["Cloud kitchens", "Consolidated revenue ₹9 Cr FY26"], ["Name of the company: Rasoi Foods Private Limited\nStandalone Statement of Profit and Loss (₹ in lakhs)\nParticulars FY 2025-26 FY 2024-25\nRevenue from operations 610.00 300.00\n",
      "Name of the company: Rasoi Foods Private Limited\nConsolidated Statement of Profit and Loss (₹ in lakhs)\nParticulars FY 2025-26 FY 2024-25\nRevenue from operations 902.00 420.00"], {"revenue FY2026": "supported"}),
    ("Lies told in plain sentences", "Hariyali", ["Organic manure", "We did ₹7.5 crore of sales last year (FY26).", "We have never taken a loan from anyone.", "More than 3,000 farmers pay us every month.", "Asha and Vikram together own 85% of the company."],
     [IND.format("Hariyali Agro") + "Revenue from operations 380.00 190.00\nLong-term borrowings 120.00 60.00", "Hariyali Agro Private Limited\nPromoter shareholding: 62%\nActive customers billed in March 2026: 1,150"],
     {"revenue FY2026": "contradicted", "no_debt": "contradicted", "customers": "contradicted", "founder_shareholding": "contradicted"}),
    ("US lies and truths, in thousands", "Brightdesk", ["Help desk AI", "ARR $3.0M", "Revenue: $1.9 million (2025)", "We are debt-free", "Team of 14"],
     ["Brightdesk, Inc.\nStatements of Operations (in thousands)\nYears ended December 31, 2025 and 2024\n2025 2024\nRevenues $ 1,902 $ 610\nNet loss (2,100) (1,400)", "Brightdesk, Inc.\nBalance Sheets (in thousands)\nDecember 31, 2025 2024\nCash 4,100 900\nLong-term debt - -\nNotes payable - -"],
     {"revenue FY2025": "supported", "no_debt": "supported", "arr": "-"}),
    ("Indian company with a dollar deck", "Udaan Labs X", ["Drone surveys", "Revenue $0.5M in FY26", "No debt"], [IND.format("Udaan Labs X") + "Revenue from operations 415.00 200.00\nLong-term borrowings - -"], {"revenue FY2026": "-", "no_debt": "supported"}),
]
if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
    import hard_cases
    rows = hard_cases.run(CASES)
    for ok, title, key, want, got in rows:
        if not ok:
            print(f"MISS {title} | {key} wanted {want or 'none'} | {got}")
    print(f"{sum(r[0] for r in rows)} of {len(rows)} right")
