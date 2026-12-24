"""Demo cases: an invented fund, 28 invented startups, a deck with planted errors, an
investment and some LPs. No real company is described. Remove it all with one click."""
import random
from datetime import timedelta
from pathlib import Path

from . import lps, store

ROWS = [  # name, sector, subsector, city, stage, what, revenue lakh, growth %, margin %, months of cash, valuation x revenue, competitors
    ("Udhaar Setu", "Fintech", "Lending", "Bengaluru", "Seed", "Invoice discounting for auto parts suppliers", 420, 140, -22, 16, 9, 7),
    ("Kisht Labs", "Fintech", "Lending", "Mumbai", "Pre-Series A", "Embedded credit for school fees", 910, 65, -48, 9, 14, 12),
    ("Rinmukt", "Fintech", "Lending", "Jaipur", "Seed", "Loan restructuring platform for small shops", 95, 30, -130, 5, 26, 18),
    ("Sikka Rails", "Fintech", "Payments", "Bengaluru", "Series A", "Cross-border payment collection for exporters", 1850, 115, -12, 20, 11, 9),
    ("Taptap Till", "Fintech", "Payments", "Pune", "Seed", "Soundbox payments for street vendors", 130, 45, -95, 7, 30, 34),
    ("Bharosa KYC", "Fintech", "Banking and compliance tools", "Hyderabad", "Pre-Series A", "Video KYC and fraud detection for cooperative banks", 640, 170, 4, 26, 8, 5),
    ("Khata Mitra", "Business software", "Finance and accounting", "Pune", "Seed", "Accounting software for textile traders", 310, 120, -30, 14, 10, 11),
    ("Vetan Desk", "Business software", "Finance and accounting", "Chennai", "Series A", "Payroll for factories with shift workers", 1420, 80, 6, 30, 7, 14),
    ("Sahayak Voice", "AI", "AI agents and apps", "Bengaluru", "Seed", "Voice AI that takes orders in eight Indian languages", 260, 310, -60, 13, 24, 22),
    ("Nyaymati", "Education and law", "Law", "Delhi", "Pre-Seed", "Contract management for mid-size law firms", 18, 0, -210, 11, 45, 6),
    ("Prompt Chakki", "AI", "AI agents and apps", "Gurugram", "Pre-Seed", "AI agent for insurance claim forms", 22, None, -260, 8, 70, 41),
    ("Drishti Yard", "AI", "Vision and robotics", "Chennai", "Seed", "Computer vision for container yards", 380, 150, -18, 19, 12, 4),
    ("Garuda Inspect", "AI", "Vision and robotics", "Hyderabad", "Series A", "Drone inspection of power lines", 1180, 95, -9, 17, 10, 8),
    ("Swasth Ghar", "Health", "Care delivery", "Kochi", "Seed", "Home healthcare after surgery", 540, 70, -14, 12, 5, 16),
    ("Nabz Diagnostics", "Health", "Diagnostics and devices", "Bengaluru", "Pre-Series A", "Handheld ECG medical device for rural clinics", 460, 105, -38, 15, 13, 6),
    ("Aushadh Fold", "Health", "Biotech and pharma", "Hyderabad", "Seed", "Drug discovery for resistant infections", None, None, None, 22, None, 5),
    ("Urja Swap", "Climate and mobility", "Electric vehicles", "Pune", "Series A", "Battery swapping for cargo rickshaws", 2100, 160, -55, 8, 9, 19),
    ("Vidyut Lane", "Climate and mobility", "Electric vehicles", "Delhi", "Seed", "EV charging in housing societies", 150, 90, -85, 10, 22, 27),
    ("Suraj Ledger", "Climate and mobility", "Energy", "Ahmedabad", "Pre-Series A", "Solar financing software for installers", 730, 125, 2, 24, 8, 7),
    ("Kachra Coin", "Climate and mobility", "Carbon and waste", "Indore", "Seed", "Recycling marketplace for factory plastic waste", 880, 60, -5, 13, 3, 9),
    ("Mitti Foods", "Consumer", "Brands", "Jaipur", "Seed", "Millet snack brand", 620, 40, -28, 6, 4, 60),
    ("Dus Minute Dawa", "Consumer", "Quick commerce and marketplaces", "Mumbai", "Series A", "Quick commerce for medicines", 3900, 210, -90, 7, 7, 25),
    ("Malgadi", "Industry and supply chain", "Logistics", "Nagpur", "Pre-Series A", "Freight matching for return trucks", 1650, 85, -7, 14, 4, 21),
    ("Khet Signal", "Industry and supply chain", "Agriculture", "Nagpur", "Seed", "Crop advice for cotton farmers by phone", 110, 55, -75, 18, 18, 13),
    ("Eent Direct", "Industry and supply chain", "Construction and property", "Surat", "Seed", "Building materials ordering for small builders", 1240, 50, -4, 9, 2, 17),
    ("Antariksh Loom", "Deeptech", "Space", "Bengaluru", "Pre-Series A", "Satellite thermal imaging payloads", 290, 180, -120, 21, 35, 3),
    ("Silicon Beej", "Deeptech", "Semiconductors", "Bengaluru", "Seed", "Chip design for smart meters", 85, None, -190, 23, 60, 4),
    ("Pathshala Plus", "Education and law", "Education", "Lucknow", "Seed", "Test prep in Hindi for state exams", 270, -25, -65, 4, 8, 48),
]
FOUNDERS = ["Asha Demo", "Vikram Sample", "Nisha Example", "Rahul Demo", "Meera Sample", "Kabir Example"]


def startups(today=None):
    today, rng, out = today or store.now().date(), random.Random(5), []
    for i, (name, sector, sub, city, stage, what, rev, growth, margin, months, multiple, rivals) in enumerate(ROWS):
        lakh = 1e5
        item = {"name": name, "sector": sector, "subsector": sub, "city": city, "stage": stage, "about": what, "competitors": rivals, "founded": 2018 + i % 7,
                "founders": FOUNDERS[i % len(FOUNDERS)], "employees": rng.randint(8, 140),
                "last_round_date": (today - timedelta(days=rng.randint(40, 330) if sub in ("AI agents and apps", "Vision and robotics", "Electric vehicles", "Lending") else rng.randint(200, 700))).isoformat()}
        if rev is not None:
            item["revenue"] = rev * lakh
            if growth is not None:
                item["prev_revenue"] = round(rev * lakh / (1 + growth / 100))
            item["profit"] = round(rev * lakh * margin / 100)
            burn = max(-item["profit"] / 12, 4e5)
            item |= {"burn": round(burn), "cash": round(burn * months), "valuation": round(rev * lakh * multiple), "debt": round(rev * lakh * rng.choice([0, 0, 0.1, 0.4]))}
            item["ask"] = round(item["valuation"] * rng.uniform(0.1, 0.24))
        else:
            item |= {"burn": 15e5, "cash": 15e5 * months, "ask": 12e7}
        item["funding"] = round((item.get("ask") or 1e7) * rng.uniform(0.2, 0.9))
        out.append(item)
    return out


PROFILE = {"fund": "Demo Seed Fund", "sender": "Demo Partner", "pitch": "We back software and fintech founders in India from seed to Series A.", "fund_size": 100e7,
           "sectors": ["Fintech", "Business software", "AI / Vision and robotics"], "stages": ["seed", "pre-series a", "series a"], "cities": [], "cheque_min": 1e7, "cheque_max": 6e7}


def load(team, samples=None):
    """Safe to run twice. Your own profile and startups are left alone."""
    store.save_startups(team, startups(), "Demo", demo=True)
    if not store.get_profile(team).get("fund"):
        store.save_profile(team, PROFILE | store.get_profile(team))
    for lp in lps.SEED:
        store.save_contact(team, "lp", lp["name"], **{k: v for k, v in lp.items() if k != "name"})
    folder = Path(samples or Path(__file__).resolve().parent.parent / "samples" / "demo")
    names = {d.name for d in store.list_deals(team, size=200)[0]}
    if folder.exists() and "Bahikhata Cloud (demo)" not in names:
        files = [{"name": f, "data": (folder / f).read_bytes(), "role": r} for f, r in (("sample-deck.pdf", "deck"), ("sample-accounts.pdf", "document"), ("sample-questionnaire.pdf", "document"), ("sample-term-sheet.pdf", "termsheet"))]
        store.add_deal(team, "Bahikhata Cloud (demo)", files, {"sells": "Accounting software for wholesale traders", "court_cases": "0", "company_status": "Active", "epfo_count": "29"})
        held = store.add_deal(team, "Drishti Yard (demo)", [{"name": "deck.txt", "role": "deck", "data": b"Drishti Yard, an invented startup\nComputer vision for container yards\nRevenue of Rs 3.8 crore in FY2026\n14 paying customers\nTeam of 31"}], {"sells": "Computer vision for container yards"})
        store.decide(team, held, "invested", "Demo investment")
        today = store.now().date()
        store.save_holding(team, held, cost=3e7, date=(today - timedelta(days=560)).isoformat(), value=5.1e7, value_basis="Price of last round", returned=0.0)
        month = lambda back: f"{(today.year * 12 + today.month - 1 - back) // 12}-{(today.year * 12 + today.month - 1 - back) % 12 + 1:02d}"
        store.save_update(team, held, month(2), {"revenue": 31e5, "cash": 2.1e7, "burn": 14e5, "customers": 13, "employees": 29}, "")
        store.save_update(team, held, month(1), {"revenue": 38e5, "cash": 1.7e7, "burn": 19e5, "customers": 14, "employees": 31}, "Won a second port terminal. Burn rose with two hires.")


def remove(team):
    """Takes the demo out, with the demo fund's settings. What you set yourself stays."""
    store.remove_demo(team)
    mine = store.get_profile(team)
    if mine.get("fund") == PROFILE["fund"]:
        store.save_profile(team, {k: v for k, v in mine.items() if PROFILE.get(k) != v})
