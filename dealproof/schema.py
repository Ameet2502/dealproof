from __future__ import annotations

from pydantic import BaseModel

VERIFIED = "verified"          # matches an independent or official record
SUPPORTED = "supported"        # matches the founder's own documents only
CONTRADICTED = "contradicted"  # a record says something different
NOT_PROVEN = "not_proven"      # nothing we have settles it

INDEPENDENT = "independent"
FOUNDER = "founder"


class Page(BaseModel):
    file: str
    number: int
    text: str
    role: str = "deck"      # deck | document
    trust: str = FOUNDER


class Claim(BaseModel):
    metric: str
    quote: str
    file: str
    page: int
    value: float | None = None
    unit: str = "text"      # money | count | percent | months | year | bool | text
    currency: str | None = None
    period: str | None = None
    status: str = NOT_PROVEN
    reason: str = ""
    evidence: list[str] = []


class Fact(BaseModel):
    key: str
    value: float | None = None
    text: str | None = None
    period: str | None = None
    currency: str | None = None
    source: str
    page: int | None = None
    trust: str = FOUNDER

    def where(self):
        tag = "independent record" if self.trust == INDEPENDENT else "founder-supplied"
        page = f", page {self.page}" if self.page else ""
        return f"{self.source}{page} ({tag})"


class Flag(BaseModel):
    severity: str           # blocker | major | minor
    title: str
    detail: str
    source: str = ""
