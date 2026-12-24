import pytest

import hard_cases
import hard_cases_2
import hard_cases_3
import hard_files
from dealproof import pipeline


@pytest.mark.parametrize("cases", [hard_cases.CASES, hard_cases_2.CASES, hard_cases_3.CASES], ids=["layouts", "honest decks", "other wording"])
def test_papers_laid_out_like_real_ones(cases):
    misses = [row[1:] for row in hard_cases.run(cases) if not row[0]]
    assert not misses, misses


@pytest.mark.parametrize("case", hard_files.CASES, ids=[c[0] for c in hard_files.CASES])
def test_real_files(case):
    name, deck, deck_name, papers, want = case
    r = pipeline.run(name, [{"name": deck_name, "data": deck, "role": "deck"}] + [{"name": n, "data": d, "role": "document"} for n, d in papers])
    for key, status in want.items():
        metric, _, period = key.partition(" ")
        got = [c["status"] for c in r["claims"] if c["metric"] == metric and (not period or c["period"] == period)]
        assert "contradicted" not in got if status == "-" else got and set(got) == {status}, (key, got)
    accused = {c["metric"] for c in r["claims"] if c["status"] == "contradicted"}
    assert accused == {k.split()[0] for k, v in want.items() if v == "contradicted"}


def test_a_units_mix_up_is_not_called_a_lie():
    r = pipeline.run("Plain", [{"name": "d.txt", "data": b"Revenue Rs 4.1 Cr in FY26", "role": "deck"}, {"name": "a.txt", "data": b"Plain Private Limited\nParticulars FY26 FY25\nRevenue from operations 41,000 20,000", "role": "document"}])
    claim = next(c for c in r["claims"] if c["metric"] == "revenue")
    assert claim["status"] == "not_proven" and "unit" in claim["reason"]
