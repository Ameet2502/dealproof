"""A pack holds everything that changes by country: number formats, years,
company IDs, public records and red flags. Add a country by adding a file here."""
from importlib import import_module


def load(name):
    if name not in {"india"}:
        raise ValueError(f"No country pack called {name!r}")
    return import_module(f"{__name__}.{name}")
