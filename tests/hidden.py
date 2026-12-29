"""A test written by another AI model (gpt-oss-120b), which never saw the checker. The people and tools that build the
checker opened it only after the build was locked. It counts once: after a change made because of it, write a new one.

    python tests/hidden.py [hidden2.json] [--ai]

Decided before the first run, without changing the checker: {p} gets a % sign where the writer left it out, "FY {fy}" gets
only the year, a revenue line with no year gets "FY26: " in front, the papers get the startup's name, and the words "(it may be 0)", which the writer copied from its instructions, are taken out of the papers.
Decided after the first run of hidden4.json: "₹{m}" and "FY{fy}" lose the sign and the letters, because the amount and the
year already carry them and the slides said "₹₹4 crore in FYFY26". On that first run it caught 76% (usual records) and 69% (new ones).
"""
import json, random, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dealproof import critic, llm, pipeline  # noqa: E402

FILE = next((a for a in sys.argv[1:] if a.endswith(".json")), "hidden.json")  # hidden2.json is the harder one
EXAM = json.loads((Path(__file__).parent / FILE).read_text())
EXAM = EXAM if "rest" in EXAM else {"claims": EXAM["claims"], "rest": {"records": EXAM["records"], "distractors": EXAM["lookalikes"]}}
MARKS = dict(revenue={"m", "fy"}, growth={"p"}, customers={"n"}, founder_shareholding={"p"}, no_debt=set(), no_litigation=set(), incorporated={"y"}, funding_raised={"m"})
CELLS = {"rev_now", "rev_before", "loan", "founders", "others", "customers", "cases", "raised", "year"}
marks = lambda t: re.findall(r"\{(\w+)\}", t)
MARKS = {k: v for k, v in MARKS.items() if any(EXAM["claims"].get(k, []))}  # a kind the writer left empty isn't tested
EXAM["claims"]["revenue"] = [t if "{fy}" in t else "{fy}: " + t for t in EXAM["claims"].get("revenue", [])]
NAMED = re.compile(r"XYZ Solutions(?: Ltd)?|(?<=Company: ).+|(?<=Startup: ).+|(?<=Entity: ).+|(?<=Enterprise: ).+|Healthify Labs Ltd|GreenLeaf Agro Ltd|GreenTech Innovations Pvt Ltd")
SAY = {k: [t for t in EXAM["claims"][k] if set(marks(t)) == need and len(marks(t)) == len(need)] for k, need in MARKS.items()}
PAPERS = [t if isinstance(t, str) else "\n".join(map(str, t)) for t in EXAM["rest"]["records"]]
PAPERS = [re.sub(r" \(it may be [\d.]+\)", "", t) for t in PAPERS if set(marks(t)) == CELLS]


def money(r, v):
    c = v / 1e7
    return r.choice([f"₹{c:.2f} crore", f"Rs. {v/1e5:,.1f} lakhs", f"INR {c:.2f} Cr", f"₹{v/1e6:.1f} million", f"₹{c:.2f} Cr"])


def startup(r, i):
    r0 = r.uniform(3e6, 6e7); r1 = r0 * r.uniform(1.15, 2.9)
    t = dict(revenue=r1, growth=(r1 / r0 - 1) * 100, customers=r.randint(15, 1500), founder_shareholding=r.randint(40, 85), no_debt=True, no_litigation=True, incorporated=r.randint(2017, 2024), funding_raised=r.uniform(4e6, 9e7))
    lies = {k for k in t if r.random() < .4}
    said, lines = {}, []
    for k, v in t.items():
        if k not in SAY:
            continue
        x = v
        if k in lies and v is not True:
            x = v + r.choice([-2, -1, 1, 2]) if k == "incorporated" else min(97, v + r.randint(6, 14)) if k == "founder_shareholding" else v * r.uniform(1.3, 2.6) + (8 if k in ("growth", "customers") else 0)
        said[k] = re.sub(r"\{p\}(?!\s*(?:%|per))", "{p}%", r.choice(SAY[k])).replace("FY {fy}", "{fy}").replace("FY{fy}", "{fy}").replace("₹{m}", "{m}").format(m=money(r, x) if k in ("revenue", "funding_raised") else "", p=round(x), n=f"{round(x):,}", y=int(x), fy=r.choice(["FY26", "FY2025-26", "FY 2026"]))
        lines.append(said[k])
    others = r.sample(EXAM["rest"]["distractors"], 5)
    lines += others; r.shuffle(lines)
    loan = r.uniform(8e5, 3e7) if "no_debt" in lies else 0
    cells = dict(rev_now=f"{r1/1e5:,.2f}", rev_before=f"{r0/1e5:,.2f}", loan=f"{loan/1e5:,.2f}", founders=t["founder_shareholding"], others=100 - t["founder_shareholding"], customers=t["customers"],
                 cases=r.randint(1, 3) if "no_litigation" in lies else 0, raised=f"{t['funding_raised']/1e5:,.2f}", year=t["incorporated"])
    paper = re.sub(r"\{(\w+)\}", lambda m: str(cells[m[1]]), PAPERS[i % len(PAPERS)])
    paper = NAMED.sub(f"Fresh {i} Private Limited", paper)
    usual = (f"Name of the company: Fresh {i} Private Limited\nAll amounts in ₹ lakhs\nParticulars  Note No.  31 March 2026  31 March 2025\nRevenue from operations  14  {r1/1e5:.2f}  {r0/1e5:.2f}\nShort-term borrowings  8  {loan/1e5:.2f}  0.00\n"
             f"Founders' shareholding: {cells['founders']}%\nActive customers: {cells['customers']}\nPending court cases: {cells['cases']}\nAmount raised by share allotment: ₹{t['funding_raised']/1e5:.2f} lakh\nDate of incorporation: 14 June {cells['year']}")
    return t, lies, said, lines, others, {"usual": usual, "new": paper}


def main(n=120):
    model = llm.from_env() if "--ai" in sys.argv else None
    critic.ai_view = lambda *a: (None, 0)
    print({k: len(v) for k, v in SAY.items()}, "wordings,", len(PAPERS), "record layouts,", len(EXAM["rest"]["distractors"]), "look-alike lines. Reader:", model.name if model else "no AI service")
    for layout in ("usual", "new"):
        r, caught, lies_n, wrong, true_n, okay, noise, noise_n, per, why, bad = random.Random(20261228), 0, 0, 0, 0, 0, 0, 0, {}, {}, set()
        for i in range(n):
            t, lies, said, lines, others, papers = startup(r, i)
            claims = pipeline.run(f"Fresh {i}", [{"name": "deck.txt", "data": "\n".join(lines).encode(), "role": "deck"}, {"name": "records.txt", "data": papers[layout].encode(), "role": "document"}], llm=model)["claims"]
            mine = [c for c in claims if not any(c["quote"].strip() in o or o in c["quote"] for o in others)]
            for c in claims:
                if c not in mine and c["status"] == "contradicted":
                    noise += 1; bad.add((c["metric"], c["quote"]))
            noise_n += len(others)
            for k in SAY:
                got = [c["status"] for c in mine if c["metric"] == k]
                s = "contradicted" if "contradicted" in got else got[0] if got else "not noticed"
                if k in lies:
                    lies_n += 1; caught += s == "contradicted"; p = per.setdefault(k, [0, 0]); p[1] += 1; p[0] += s == "contradicted"
                    if s != "contradicted": why.setdefault((k, s), set()).add(re.sub(r"\d[\d,.]*", "#", said[k]) if s == "not noticed" else (i % len(PAPERS) if layout == "new" else said[k]))
                else:
                    true_n += 1; wrong += s == "contradicted"; okay += s == "supported"
                    if s == "contradicted": bad.add((k, said[k], i % len(PAPERS)))
        print(f"\n{layout} records: false claims caught {caught}/{lies_n} = {caught/lies_n:.0%} | true claims wrongly flagged {wrong}/{true_n} | true claims confirmed {okay}/{true_n} | look-alike lines wrongly flagged {noise}/{noise_n}")
        print({k: f"{a}/{b}" for k, (a, b) in per.items()})
        if "-v" in sys.argv:
            for k, v in why.items(): print("  missed", k, sorted(v, key=str)[:30])
            for b in sorted(bad, key=str): print("  wrong", b)


if __name__ == "__main__":
    main()
