"""Makes invented startups with known lies in their decks and counts what is caught.

    python tests/evaluate.py            built-in rules
    python tests/evaluate.py --ai       with the model set in .env

The decks are synthetic and were written by the same author as the checker, so
treat the score as a safety net for changes, not as real-world accuracy."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dealproof import llm, pipeline  # noqa: E402

SAY = {
    "revenue": ["Revenue of {m} in {fy}", "{fy} revenue: {m}", "We closed {fy} with a turnover of {m}", "{fy} | Net sales | {m}", "Topline {m} ({fy})", "Clocked {m} in {fy} revenues", "Our customers paid us {m} in {fy}"],
    "growth": ["Grew {p}% YoY", "{p}% year-on-year growth", "YoY growth: {p}%", "Business expanded {p} percent over the previous year"],
    "customers": ["{n} paying customers", "Trusted by {n}+ clients", "Customers: {n}", "{n} businesses use us every month and pay for it"],
    "founder_shareholding": ["Founders hold {p}%", "Founder stake {p}%", "Cap table: founders own {p}% post seed", "Promoter group: {p}%"],
    "no_debt": ["Debt free", "We have zero debt", "No loans on the books", "Never borrowed a rupee"],
    "no_litigation": ["No pending litigation", "No ongoing legal cases", "Clean legal record"],
    "incorporated": ["Incorporated in {y}", "Registered in {y}", "Company formed {y}"],
    "funding_raised": ["Raised {m} to date", "{m} raised from angels", "Total funding so far: {m}", "Angels have put in {m}"],
}


def rupees(rng, v):
    return rng.choice([lambda: f"₹{v / 1e7:.2f} Cr", lambda: f"Rs. {v / 1e5:.1f} lakhs", lambda: f"INR {v / 1e7:.2f} crore", lambda: f"₹{v / 1e5:.0f}L"])()


def startup(rng, i):
    year, r0 = rng.choice([2019, 2020, 2021, 2022]), rng.uniform(4e6, 9e7)
    r1 = r0 * rng.uniform(1.2, 3.5)
    truth = {"revenue": r1, "growth": (r1 / r0 - 1) * 100, "customers": rng.randint(20, 900), "founder_shareholding": rng.randint(45, 90),
             "no_debt": True, "no_litigation": True, "incorporated": year, "funding_raised": rng.uniform(5e6, 6e7)}
    lies = {k for k in truth if rng.random() < 0.35}
    loan, cases = (rng.uniform(1e6, 2e7) if "no_debt" in lies else 0), (rng.randint(1, 4) if "no_litigation" in lies else 0)
    said, lines = {}, ["Example Startup", "We sell software to small businesses", "Target revenue of ₹90 Cr in FY2029"]
    for k, true in truth.items():
        v = true
        if k in lies and not isinstance(true, bool):
            v = true + rng.choice([1, 2]) if k == "incorporated" else (min(99, true + rng.randint(5, 9)) if k == "founder_shareholding" else true * rng.uniform(1.35, 2.5) + (10 if k in ("growth", "customers") else 0))
        said[k] = rng.choice(SAY[k])
        lines.append(said[k].format(m=rupees(rng, v) if k in ("revenue", "funding_raised") else "", p=round(v), n=f"{round(v):,}", y=int(v), fy=rng.choice(["FY26", "FY2026", "FY 2025-26"])))
    accounts = f"""Name of the company: Example {i} Private Limited
CIN: U72900KA{year}PTC{100000 + i}
All amounts in ₹ lakhs
Particulars  Note No.  31 March 2026  31 March 2025
Revenue from operations  14  {r1 / 1e5:.2f}  {r0 / 1e5:.2f}
Short-term borrowings  8  {loan / 1e5:.2f}  0.00
Founders' shareholding: {truth['founder_shareholding']}%
Active customers: {truth['customers']}
Pending court cases: {cases}
Amount raised by share allotment: ₹{truth['funding_raised'] / 1e5:.2f} lakh"""
    files = [{"name": "deck.txt", "data": "\n".join(lines).encode(), "role": "deck"}, {"name": "accounts.txt", "data": accounts.encode(), "role": "document"}]
    return files, truth, lies, said


def main(n=200, seed=7, verbose=True):
    rng, model = random.Random(seed), llm.from_env() if "--ai" in sys.argv else None
    n = 20 if model else n
    caught = lies_n = false_alarm = honest = missed_read = 0
    unread = {}
    for i in range(n):
        files, truth, lies, said = startup(rng, i)
        claims = {}
        for c in pipeline.run("Example", files, llm=model)["claims"]:
            if c["metric"] not in claims or c["status"] == "contradicted":
                claims[c["metric"]] = c["status"]
        for k in truth:
            if k not in claims:
                missed_read += 1
                unread[said[k]] = unread.get(said[k], 0) + 1
            if k in lies:
                lies_n += 1
                caught += claims.get(k) == "contradicted"
            else:
                honest += 1
                false_alarm += claims.get(k) == "contradicted"
    if verbose:
        print(f"{n} invented startups, {lies_n + honest} claims")
        print(f"False claims caught:        {caught} of {lies_n} ({caught / lies_n:.0%})")
        print(f"True claims wrongly flagged: {false_alarm} of {honest} ({false_alarm / honest:.1%})")
        print(f"Claims not noticed at all:  {missed_read}", unread)
    return caught / lies_n, false_alarm / honest


if __name__ == "__main__":
    main()
