"""Fresh test: claim wordings and record layouts written WITHOUT reading the detection rules.

Rules for this file: run it, publish the score, never tune the checker on it.
Once a rule is changed because of a miss found here, this stops being a fresh test.
    python tests/fresh_test.py          built-in rules
    python tests/fresh_test.py --ai     with the model set in .env

With --ai, a startup counts only when the model read both the deck and the records. If the model stops
answering (a free daily limit, say), the test stops, keeps what is done and goes on from there next time.
"""
import hashlib, json, random, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dealproof import critic, llm, pipeline  # noqa: E402

SAY = {
 "revenue": ["We ended {fy} at {m} in sales", "Sales touched {m} during {fy}", "{m} booked as income from customers, {fy}", "In {fy} the business brought in {m}",
   "{fy} was a {m} year for us", "Annual sales crossed {m} in {fy}", "Top line for {fy} came to {m}", "We billed clients {m} across {fy}",
   "Money earned from customers in {fy}: {m}", "{m} of revenue recognised in {fy}", "Our {fy} numbers: {m} revenue", "Total sales, {fy}: {m}"],
 "growth": ["Sales are up {p}% on last year", "Revenue climbed {p}% in twelve months", "We are {p}% bigger than a year ago", "{p}% higher revenue than the prior year",
   "Annual growth of {p}%", "Expanding at {p}% a year", "Top line rose by {p}% versus the previous financial year", "{p}% annual revenue growth",
   "Revenue jumped {p}% compared with FY25", "Last year we grew by {p}%"],
 "customers": ["{n} companies pay us today", "We serve {n} active accounts", "{n} businesses on paid plans", "Our customer base stands at {n}", "{n} live customers",
   "Used and paid for by {n} firms", "{n} active clients as of March 2026", "Customer count: {n}", "Over {n} customers served this year", "{n} paying accounts"],
 "founder_shareholding": ["The founding team owns {p}% of the company", "{p}% of equity sits with the founders", "Founders' equity: {p}%", "We, the founders, still own {p}%",
   "Founder ownership is {p}% after the seed round", "{p}% founder-owned", "Founders retain {p}% of the shares", "Shareholding: founders {p}%, others the rest", "The two of us hold {p}% together"],
 "no_debt": ["The company has not taken any loans", "Zero borrowings", "We carry no debt", "There is nothing owed to banks or lenders", "Balance sheet free of borrowings",
   "No bank loans, no venture debt", "Entirely equity funded, no debt taken", "We don't owe money to any lender", "No outstanding loans or credit lines"],
 "no_litigation": ["No lawsuits against the company", "There are no court cases involving us", "Not party to any legal dispute", "Zero litigation", "We face no legal proceedings",
   "The company has never been sued", "No disputes in any court", "No legal matters outstanding"],
 "incorporated": ["Founded as a private limited company in {y}", "The company was set up in {y}", "In business since {y}", "Incorporation year: {y}", "Private limited since {y}",
   "Started operations and incorporated in {y}", "Established {y}", "Legal entity created in {y}"],
 "funding_raised": ["We have raised {m} so far", "Total funding to date: {m}", "{m} raised from angels and early investors", "Backed with {m} of investor money", "Investors have put in {m}",
   "Seed round of {m} closed", "{m} in equity funding received", "We closed our seed at {m}", "Capital raised till now: {m}"],
}
def money(r, v):
    c = v / 1e7
    return r.choice([f"₹{c:.2f} crore", f"Rs. {v/1e5:,.1f} lakhs", f"INR {c:.2f} Cr", f"Rs {c:.2f} crores", f"₹{v/1e6:.1f} million", f"₹{c:.2f} Cr"])

def records(layout, i, y, t, r1, r0, loan, cases):
    L = lambda v: f"{v/1e5:,.2f}"
    if layout == "familiar":   # same layout as the old benchmark, so only the deck wording is new
        return f"""Name of the company: Fresh {i} Private Limited
CIN: U72900KA{y}PTC{200000+i}
All amounts in ₹ lakhs
Particulars  Note No.  31 March 2026  31 March 2025
Revenue from operations  14  {r1/1e5:.2f}  {r0/1e5:.2f}
Short-term borrowings  8  {loan/1e5:.2f}  0.00
Founders' shareholding: {t['founder_shareholding']}%
Active customers: {t['customers']}
Pending court cases: {cases}
Amount raised by share allotment: ₹{t['funding_raised']/1e5:.2f} lakh"""
    return f"""FRESH {i} PRIVATE LIMITED
Corporate Identity Number U62099MH{y}PTC{300000+i}
Date of incorporation: 14 June {y}
Statement of Profit and Loss for the year ended 31 March 2026 (Rs. in lakhs)
                              FY 2025-26    FY 2024-25
Sale of services              {L(r1)}      {L(r0)}
Total revenue                 {L(r1)}      {L(r0)}
Balance Sheet as at 31 March 2026 (Rs. in lakhs)
Unsecured loans from banks    {L(loan)}      0.00
Shareholding pattern
Founders  {t['founder_shareholding']}%
Other shareholders  {100-t['founder_shareholding']}%
Number of paying customers as on 31 March 2026: {t['customers']}
Litigation: {('%d case(s) pending before the district court' % cases) if cases else 'nil'}
Total securities premium and share capital received from investors: Rs. {L(t['funding_raised'])} lakhs"""

def startup(r, i, layout):
    r0 = r.uniform(3e6, 6e7); r1 = r0 * r.uniform(1.15, 2.9); y = r.randint(2017, 2024)
    t = {"revenue": r1, "growth": (r1/r0-1)*100, "customers": r.randint(15, 1500), "founder_shareholding": r.randint(40, 85), "no_debt": True, "no_litigation": True, "incorporated": y, "funding_raised": r.uniform(4e6, 9e7)}
    lies = {k for k in t if r.random() < .4}
    loan = r.uniform(8e5, 3e7) if "no_debt" in lies else 0; cases = r.randint(1, 3) if "no_litigation" in lies else 0
    said, lines = {}, [f"Fresh {i}", "Investor presentation, 2026"]
    for k, v in t.items():
        x = v
        if k in lies and v is not True:
            x = v + r.choice([-2, -1, 1, 2]) if k == "incorporated" else min(97, v + r.randint(6, 14)) if k == "founder_shareholding" else v * r.uniform(1.3, 2.6) + (8 if k in ("growth", "customers") else 0)
        said[k] = r.choice(SAY[k])
        lines.append(said[k].format(m=money(r, x) if k in ("revenue", "funding_raised") else "", p=round(x), n=f"{round(x):,}", y=int(x) if x is not True else "", fy=r.choice(["FY26", "FY2025-26", "FY 2026"])))
    f = [{"name": "deck.txt", "data": "\n".join(lines).encode(), "role": "deck"}, {"name": "records.txt", "data": records(layout, i, y, t, r1, r0, loan, cases).encode(), "role": "document"}]
    return f, t, lies, said, lines

def check(i, f, model):
    """The status of each claim, or None when the model didn't read this startup in full."""
    out = pipeline.run(f"Fresh {i}", f, llm=model)
    if model and (out["meta"]["mode"] != "ai" or any("didn't read the documents" in w for w in out["warnings"])):
        print("\n".join(out["warnings"]))
        return None
    got = {}
    for c in out["claims"]:
        if c["metric"] not in got or c["status"] == "contradicted": got[c["metric"]] = c["status"]
    return got

def main():
    model, kept, done = None, None, {}
    if "--ai" in sys.argv:
        model = llm.from_env()
        if not model:
            sys.exit("No AI model is set. Fill in LLM_BASE_URL, LLM_MODEL and LLM_API_KEY in .env first.")
        critic.ai_view = lambda *a: (None, 0)  # its opinion isn't scored, so its calls are saved
        code = b"".join(p.read_bytes() for p in sorted((ROOT / "dealproof").rglob("*.py"))) + Path(__file__).read_bytes()
        kept = ROOT / f"fresh-{hashlib.sha256(code + model.name.encode()).hexdigest()[:10]}.db"  # .db files are never committed
        done = json.loads(kept.read_text()) if kept.exists() else {}
    print("Claim finder:", f"AI model ({model.name}) with the built-in rules" if model else "built-in rules, no AI")
    for layout in ("familiar", "new"):
        r = random.Random(20261227); tp = fn = fp = tn = unseen = proof = wrong_ok = 0; per = {}; miss = {}; fa = {}; t0 = time.time()
        for i in range(40):
            f, t, lies, said, lines = startup(r, i, layout)
            got = done.get(f"{layout} {i}")
            if got is None:
                got = check(i, f, model)
                if got is None:
                    sys.exit(f"STOPPED: the AI model didn't answer. {len(done)} of 80 startups are done and kept. Run the same command again later. No score yet.")
                if model:
                    done[f"{layout} {i}"] = got; kept.write_text(json.dumps(done)); print(f"{len(done)}/80", end=" ", flush=True)
            for k in t:
                s = got.get(k); wrong_ok += k in lies and s == "supported"; flag = s == "contradicted"; p = per.setdefault(k, [0, 0]); unseen += s is None; proof += s == "supported" and k not in lies
                if k in lies:
                    p[1] += 1; p[0] += flag; tp += flag; fn += not flag
                    if not flag: miss.setdefault(k + ": " + str(s), {}).setdefault(said[k], 0); miss[k + ": " + str(s)][said[k]] += 1
                else:
                    fp += flag; tn += not flag
                    if flag: fa[said[k]] = fa.get(said[k], 0) + 1
        print(f"\n== {layout} records == 40 startups, {tp+fn+fp+tn} claims, {tp+fn} false")
        print(f"False claims caught (recall): {tp}/{tp+fn} = {tp/(tp+fn):.0%} | Flags that were right (precision): {tp}/{tp+fp} = {tp/max(1,tp+fp):.0%} | True claims wrongly flagged: {fp}/{fp+tn} | True claims confirmed: {proof}/{fp+tn} | Not noticed: {unseen} | False claims wrongly confirmed: {wrong_ok}/{tp+fn} | {(time.time()-t0)/40*1000:.0f} ms each")
        print({k: f"{a}/{b}" for k, (a, b) in per.items()}); print("MISSED", json.dumps(miss, indent=1, ensure_ascii=False)); print("FALSE ALARMS", fa)

if __name__ == "__main__":
    main()
