"""A pack holds everything that changes by country: number formats, years,
company IDs, public records and red flags. Add a country by adding a file here."""
import re
from importlib import import_module

INDIAN = re.compile(r"₹|\bRs\.?\s?\d|\bRs\.|\bINR\b|\b(?:crores?|lakhs?|lacs)\b|\bCIN\b|\bGST(?:IN|R)?\b|\bPrivate Limited\b|\bPvt\b|\d\s?(?:Cr|L)\b", re.I)
ABROAD = re.compile(r"[$€£]\s?\d|\b(?:USD|EUR|GBP)\b|[£$€]['’]?000|\b(?:GmbH|Inc|LLC|Corp|PLC|Pte|Pty|SAS|B\.V)\b")


def load(name):
    if name not in {"india", "world"}:
        raise ValueError(f"No country pack called {name!r}")
    return import_module(f"{__name__}.{name}")


def pick(default, deck, papers):
    """The pack for one deal. The papers decide, as a deck for foreign investors may quote dollars for an Indian company."""
    for text in (papers, deck):
        here, away = len(INDIAN.findall(text)), len(ABROAD.findall(text))
        if here or away:
            return load("world" if away > here else "india")
    return load(default)
