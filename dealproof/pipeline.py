"""Runs the agents in order for one deal."""
from datetime import datetime, timezone

import httpx

from . import calls, config, critic, extract, ingest, market, packs, terms, verify
from .llm import LLMError
from .schema import CONTRADICTED, INDEPENDENT, NOT_PROVEN, SUPPORTED, VERIFIED, Fact

STAGES = ["Reading files", "Listing claims", "Reading records", "Matching the company",
          "Checking claims", "Building the case against", "Reading the term sheet", "Researching the market", "Preparing reference calls", "Writing the memo"]


def lookup_facts(lookups, pack):
    """Results a person typed in from the public registry sites."""
    out = []
    for site in pack.LOOKUPS:
        for key, _, kind in site["fields"]:
            raw = str(lookups.get(key) or "").strip()
            if not raw:
                continue
            fact = Fact(key=key, source=site["site"], trust=INDEPENDENT)
            if kind == "number":
                try:
                    fact.value = float(raw.replace(",", ""))
                except ValueError:
                    continue
            elif kind == "money":
                found = pack.find_money(raw if any(ch.isalpha() or ch == "₹" for ch in raw) else "₹" + raw)
                if not found:
                    continue
                fact.value, fact.currency = found[0][0], found[0][1]
            else:
                fact.text = raw
            out.append(fact)
    return out


def run(name, files, lookups=None, llm=None, on_stage=lambda s: None):
    """files: list of dicts with name, data, role ('deck' or 'document'), official (bool)."""
    warnings, pages = [], []
    on_stage(STAGES[0])
    for f in files:
        on_stage(STAGES[0])  # says "still alive" for each file, as pictures can take minutes
        try:
            got, warn = ingest.read(f["name"], f["data"], f["role"], INDEPENDENT if f.get("official") else "founder")
        except ingest.Unreadable as exc:
            warnings.append(str(exc))
            continue
        pages += got
        warnings += warn
    deck = [p for p in pages if p.role == "deck"]
    docs = [p for p in pages if p.role == "document"]
    sheet = [p for p in pages if p.role == "termsheet"]
    if not any(p.text.strip() for p in deck):
        raise ingest.Unreadable("No readable text was found in the deck. If it is a scan or all images, export it again with real text.")

    pack = packs.pick(config.COUNTRY_PACK, "\n".join(p.text for p in deck), "\n".join(p.text for p in docs))
    mode, rejected = "ai" if llm else "rules", 0
    on_stage(STAGES[1])
    claims = extract.claims_by_rules(deck, pack)
    if llm:
        try:
            found, rejected = extract.claims_by_ai(deck, pack, llm)
            claims = extract.dedupe(found + claims) if found else claims
        except LLMError as exc:
            mode = "rules"
            warnings.append(f"The AI model didn't answer ({exc}), so built-in rules read this deck. Check it again later for a fuller read.")
    claims = extract.own_claims(claims, deck, name)
    on_stage(STAGES[2])
    facts = extract.facts_by_rules(docs, pack)
    if llm and docs:
        try:
            found, n = extract.facts_by_ai(docs, pack, llm)
            rejected += n
            have = {(f.key, f.period, f.source) for f in facts}
            facts += [f for f in found if (f.key, f.period, f.source) not in have]
        except LLMError as exc:
            warnings.append(f"The AI model didn't read the documents ({exc}), so built-in rules did.")
    facts += lookup_facts(lookups or {}, pack)

    on_stage(STAGES[3])
    entity, facts, flags = verify.match_company(name, facts, pack)
    on_stage(STAGES[4])
    rec = verify.Records(facts)
    for c in claims:
        verify.check(c, rec, claims, pack)
    verify.doubt_other_company(claims, entity)
    flags += verify.cross_checks(facts, claims, pages, pack) + pack.red_flags(facts, rec.get)
    flags.sort(key=lambda f: ("blocker", "major", "minor").index(f.severity))

    on_stage(STAGES[5])
    against, view, others, dropped = critic.case_against(claims, flags), None, [], 0
    if llm:
        try:
            view, dropped = critic.ai_view(llm, pages, claims, flags)
            if config.env("CRITIC_PANEL") == "1":
                others = critic.panel(llm, pages, claims, flags)
        except LLMError as exc:
            warnings.append(f"The AI critic was unavailable ({exc}). The findings below don't depend on it.")
    on_stage(STAGES[6])
    term_sheet = terms.review(sheet, pack, llm) if any(p.text.strip() for p in sheet) else None
    inputs = lookups or {}
    on_stage(STAGES[7])
    study = None
    if inputs.get("sells") and market.enabled():
        try:
            study = market.run(inputs["sells"], pack.NAME, llm)
        except httpx.HTTPError as exc:
            warnings.append(f"Market research was skipped: the search service didn't answer ({type(exc).__name__}).")
    elif inputs.get("sells"):
        warnings.append("Market research was skipped: no search key is set. Add one to .env.")
    on_stage(STAGES[8])
    heard = calls.compare(inputs["call_notes"], claims, llm) if inputs.get("call_notes") else None
    on_stage(STAGES[9])
    missing = [title for _, title, keys in pack.DOCUMENTS if not any(rec.get(k) for k in keys)]
    title, why = critic.next_step(claims, flags)
    unread = extract.unread_numbers(deck, claims, pack)
    if unread:
        warnings.append(f"{len(unread)} line(s) with a figure weren't checked. Look at them yourself: " + "; ".join(unread[:12]))
    if title.startswith("Clear") and len(unread) >= max(2, len(claims) / 2):
        title, why = "Too little of the deck was checked", "No contradiction was found, but many figures weren't recognised. They are listed below. Check them by hand before you decide."
    order = [CONTRADICTED, NOT_PROVEN, SUPPORTED, VERIFIED]
    claims.sort(key=lambda c: (order.index(c.status), c.metric == "other", c.page))
    return {
        "company": name, "ask": extract.the_ask(deck, pack), "entity": entity, "country": pack.NAME,
        "next_step": {"title": title, "why": why},
        "counts": {s: sum(c.status == s for c in claims) for s in order},
        "claims": [c.model_dump() | {"label": critic.label(c)} for c in claims],
        "flags": [f.model_dump() for f in flags],
        "case_against": against, "ai_view": view, "panel": others, "terms": term_sheet,
        "questions": critic.questions(claims, flags, missing),
        "call_scripts": calls.scripts(claims), "calls": heard, "market": study,
        "missing": missing, "data_age": pack.data_age_note(facts), "warnings": warnings,
        "facts": [f.model_dump() for f in facts], "sells": (lookups or {}).get("sells", ""), "deck_text": " ".join(p.text for p in deck)[:3000],
        "meta": {"mode": mode, "model": llm.name if llm else None, "rejected_ai_items": rejected, "dropped_ai_sentences": dropped,
                 "pages": len(pages), "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
    }
