"""Deals, files and the job queue in one database: SQLite on a laptop, Postgres in production."""
import base64
import hashlib
import json
import os
import socket
import threading
import uuid
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import (delete as delete_rows, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint,
                        create_engine, event, func, or_, select, update)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, deferred, mapped_column

from . import config

STALE = timedelta(minutes=15)
MAX_ATTEMPTS = 3
work_waiting = threading.Event()  # set when a deal joins the queue
now = lambda: datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Deal(Base):
    __tablename__ = "deals"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    team: Mapped[str] = mapped_column(String(80), index=True)
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)  # queued running done failed
    stage: Mapped[str] = mapped_column(String(80), default="Waiting in line")
    error: Mapped[str] = mapped_column(Text, default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lookups: Mapped[str] = mapped_column(Text, default="{}")
    report: Mapped[str | None] = deferred(mapped_column(Text, nullable=True))
    headline: Mapped[str] = mapped_column(String(120), default="")
    contradicted: Mapped[int] = mapped_column(Integer, default=0)
    decision: Mapped[str] = mapped_column(String(20), default="")
    decision_note: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    queued_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    beat_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    worker: Mapped[str] = mapped_column(String(120), default="")


class File(Base):
    __tablename__ = "files"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(12))
    official: Mapped[bool] = mapped_column(Boolean, default=False)
    data: Mapped[bytes] = deferred(mapped_column(LargeBinary))


class Holding(Base):
    __tablename__ = "holdings"
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), primary_key=True)
    cost: Mapped[float] = mapped_column(Float)
    date: Mapped[str] = mapped_column(String(10))
    value: Mapped[float] = mapped_column(Float)
    value_basis: Mapped[str] = mapped_column(String(200), default="")
    returned: Mapped[float] = mapped_column(Float, default=0)


class Update(Base):
    __tablename__ = "updates"
    __table_args__ = (UniqueConstraint("deal_id", "month"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), index=True)
    month: Mapped[str] = mapped_column(String(7))
    numbers: Mapped[str] = mapped_column(Text, default="{}")
    note: Mapped[str] = mapped_column(Text, default="")


class Startup(Base):
    """One row per company on your radar, whatever the source."""
    __tablename__ = "startups"
    __table_args__ = (UniqueConstraint("team", "key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    team: Mapped[str] = mapped_column(String(80), index=True)
    key: Mapped[str] = mapped_column(String(120))
    data: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(200), default="")
    deal_id: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(String(12), default="new", index=True)  # new shortlisted passed
    reason: Mapped[str] = mapped_column(String(300), default="")
    demo: Mapped[bool] = mapped_column(Boolean, default=False)
    seen_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class News(Base):
    __tablename__ = "news"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    sector: Mapped[str] = mapped_column(String(60))
    subsector: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(900))
    day: Mapped[str] = mapped_column(String(10), index=True)


class Profile(Base):
    __tablename__ = "profiles"
    team: Mapped[str] = mapped_column(String(80), primary_key=True)
    data: Mapped[str] = mapped_column(Text, default="{}")


class Contact(Base):
    """People and institutions for this app's own outreach. Separate from any other campaign."""
    __tablename__ = "contacts"
    __table_args__ = (UniqueConstraint("team", "kind", "key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    team: Mapped[str] = mapped_column(String(80), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # founder lp investor
    key: Mapped[str] = mapped_column(String(200))
    data: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(String(200), default="")
    startup_id: Mapped[str] = mapped_column(String(32), default="")
    demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Draft(Base):
    __tablename__ = "drafts"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    team: Mapped[str] = mapped_column(String(80), index=True)
    contact_id: Mapped[str] = mapped_column(String(32), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="draft", index=True)  # draft sending sent replied closed
    step: Mapped[int] = mapped_column(Integer, default=1)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Blocked(Base):
    __tablename__ = "do_not_contact"
    team: Mapped[str] = mapped_column(String(80), primary_key=True)
    email: Mapped[str] = mapped_column(String(200), primary_key=True)


class FounderCheck(Base):
    __tablename__ = "founder_checks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    team: Mapped[str] = mapped_column(String(80), index=True)
    startup_id: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(120))
    report: Mapped[str] = mapped_column(Text)
    made_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Link(Base):
    __tablename__ = "links"
    team: Mapped[str] = mapped_column(String(80), primary_key=True)
    service: Mapped[str] = mapped_column(String(40), primary_key=True)
    data: Mapped[str] = mapped_column(Text, default="")


class Seen(Base):
    """What the daily email already told a team, so nothing is repeated."""
    __tablename__ = "seen"
    team: Mapped[str] = mapped_column(String(80), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Thesis(Base):
    __tablename__ = "theses"
    team: Mapped[str] = mapped_column(String(80), primary_key=True)
    want: Mapped[str] = mapped_column(Text, default="")
    avoid: Mapped[str] = mapped_column(Text, default="")
    problems: Mapped[str] = mapped_column(Text, default="")
    last_run: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (UniqueConstraint("team", "key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    team: Mapped[str] = mapped_column(String(80), index=True)
    key: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(900))
    source: Mapped[str] = mapped_column(String(80))
    startup: Mapped[str] = mapped_column(String(120), default="")
    does: Mapped[str] = mapped_column(String(200), default="")
    why: Mapped[str] = mapped_column(String(300), default="")
    score: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(10), default="new")  # new saved hidden
    found_at: Mapped[datetime] = mapped_column(DateTime, default=now)


_args = {"connect_args": {"timeout": 30, "check_same_thread": False}} if config.DATABASE_URL.startswith("sqlite") else {"pool_pre_ping": True, "pool_recycle": 280, "pool_size": 5, "max_overflow": 10, "pool_timeout": 20}
engine = create_engine(config.DATABASE_URL, **_args)
if config.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")


@event.listens_for(engine, "before_cursor_execute", retval=True)
def _no_null_characters(conn, cursor, statement, parameters, context, executemany):
    """Postgres refuses text holding a null character, which broken files can contain."""
    fix = lambda v: v.replace("\x00", "") if isinstance(v, str) else v
    clean = lambda p: {k: fix(v) for k, v in p.items()} if isinstance(p, dict) else tuple(fix(v) for v in p)
    return statement, [clean(p) for p in parameters] if executemany else clean(parameters)


def setup():
    Base.metadata.create_all(engine)


class Event(Base):
    """Who changed what, and when."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team: Mapped[str] = mapped_column(String(80), index=True)
    who: Mapped[str] = mapped_column(String(80))
    what: Mapped[str] = mapped_column(String(200))
    link: Mapped[str] = mapped_column(String(200), default="")
    at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)


KEEP_EVENTS = 5000


def record(team, who, what, link=""):
    with Session(engine) as s:
        row = Event(team=team, who=who[:80], what=what[:200], link=link[:200])
        s.add(row)
        s.commit()
        if row.id % 200 == 0:
            old = s.scalar(select(Event.id).where(Event.team == team).order_by(Event.id.desc()).offset(KEEP_EVENTS).limit(1))
            if old:
                s.execute(delete_rows(Event).where(Event.team == team, Event.id <= old))
                s.commit()


def list_events(team, limit=200):
    with Session(engine) as s:
        return [{"who": e.who, "what": e.what, "link": e.link, "at": e.at} for e in s.scalars(select(Event).where(Event.team == team).order_by(Event.id.desc()).limit(limit))]


def name_of(team, kind, key):
    table = {"deals": Deal, "startups": Startup}.get(kind)
    if not table:
        return ""
    with Session(engine) as s:
        row = s.scalar(select(table).where(table.id == key, table.team == team))
        return "" if not row else row.name if kind == "deals" else json.loads(row.data).get("name", "")


def spend(team, what, day, most):
    """Counts one use of something limited per day. False when the day's share is gone."""
    with Session(engine) as s:
        p = s.scalar(select(Profile).where(Profile.team == team).with_for_update())
        if not p:
            p = Profile(team=team, data="{}")
            s.add(p)
        data = json.loads(p.data or "{}")
        used = data.get("used", {}).get(what, {})
        n = used.get("n", 0) if used.get("day") == day else 0
        if n >= most:
            return False
        p.data = json.dumps(data | {"used": data.get("used", {}) | {what: {"day": day, "n": n + 1}}})
        s.commit()
        return True


def progress(team):
    """(startups already written to, deal id: decision, deal id: headline)"""
    with Session(engine) as s:
        wrote = {x for x in s.scalars(select(Contact.startup_id).join(Draft, Draft.contact_id == Contact.id).where(Contact.team == team, Draft.status.in_(("sent", "replied", "closed")))) if x}
        deals = s.execute(select(Deal.id, Deal.decision, Deal.headline).where(Deal.team == team)).all()
        return wrote, {d.id: d.decision for d in deals if d.decision}, {d.id: d.headline for d in deals}


def ping():
    """True when the database answers."""
    with Session(engine) as s:
        return s.scalar(select(1)) == 1


def waiting():
    """How many deals are waiting, and for how many minutes the oldest one has been."""
    with Session(engine) as s:
        n, first = s.execute(select(func.count(), func.min(Deal.queued_at)).where(Deal.status == "queued")).one()
        return n, round((now() - first).total_seconds() / 60) if first else 0


def stored_mb():
    with Session(engine) as s:
        return round((s.scalar(select(func.sum(func.length(File.data)))) or 0) / 1024 / 1024, 1)


def add_deal(team, name, files, lookups=None):
    with Session(engine) as s:
        deal = Deal(id=uuid.uuid4().hex, team=team, name=name[:200], lookups=json.dumps(lookups or {}))
        s.add(deal)
        s.flush()
        for f in files:
            s.add(File(id=uuid.uuid4().hex, deal_id=deal.id, name=f["name"][:300], role=f["role"], official=bool(f.get("official")), data=f["data"]))
        s.commit()
        work_waiting.set()
        return deal.id


def add_to_deal(team, deal_id, files, lookups):
    """New evidence: attach it and run the checks again."""
    with Session(engine) as s:
        deal = s.scalar(select(Deal).where(Deal.id == deal_id, Deal.team == team))
        if not deal or deal.status in ("queued", "running"):
            return False
        for f in files:
            s.add(File(id=uuid.uuid4().hex, deal_id=deal.id, name=f["name"][:300], role=f["role"], official=bool(f.get("official")), data=f["data"]))
        deal.lookups = json.dumps({**json.loads(deal.lookups), **lookups})
        deal.status, deal.stage, deal.attempts, deal.error, deal.queued_at = "queued", "Waiting in line", 0, "", now()
        s.commit()
        work_waiting.set()
        return True


def get_deal(team, deal_id):
    with Session(engine) as s:
        deal = s.scalar(select(Deal).where(Deal.id == deal_id, Deal.team == team))
        if not deal:
            return None, None, []
        report = json.loads(deal.report) if deal.report else None
        files = s.execute(select(File.name, File.role, File.official).where(File.deal_id == deal_id)).all()
        s.expunge(deal)
        return deal, report, files


def list_deals(team, page=1, size=50, query=""):
    with Session(engine) as s:
        where = [Deal.team == team] + ([Deal.name.ilike(f"%{query}%")] if query else [])
        total = s.scalar(select(func.count()).select_from(Deal).where(*where))
        rows = s.scalars(select(Deal).where(*where).order_by(Deal.created_at.desc()).offset((page - 1) * size).limit(size)).all()
        s.expunge_all()
        return rows, total


def decide(team, deal_id, decision, note):
    with Session(engine) as s:
        n = s.execute(update(Deal).where(Deal.id == deal_id, Deal.team == team)
                      .values(decision=decision, decision_note=note, decided_at=now())).rowcount
        s.commit()
        return bool(n)


def delete(team, deal_id):
    with Session(engine) as s:
        deal = s.scalar(select(Deal).where(Deal.id == deal_id, Deal.team == team))
        if deal:
            for table in (File, Update, Holding):
                for row in s.scalars(select(table).where(table.deal_id == deal_id)):
                    s.delete(row)
            s.execute(update(Startup).where(Startup.deal_id == deal_id, Startup.team == team).values(deal_id=""))
            s.flush()
            s.delete(deal)
            s.commit()
        return bool(deal)


def claim_job(worker):
    """Take the next job. Safe with many workers: only one can win each deal."""
    with Session(engine) as s:
        ready = or_(Deal.status == "queued", (Deal.status == "running") & (Deal.beat_at < now() - STALE))
        deal = s.scalar(select(Deal).where(ready).order_by(Deal.queued_at).limit(1).with_for_update(skip_locked=True))
        if not deal:
            return None
        if deal.attempts >= MAX_ATTEMPTS:
            deal.status, deal.error = "failed", "This deal stopped the checker three times. Remove the last file you added and try again."
            s.commit()
            return None
        won = s.execute(update(Deal).where(Deal.id == deal.id, Deal.status == deal.status, Deal.attempts == deal.attempts)
                        .values(status="running", attempts=deal.attempts + 1, beat_at=now(), worker=worker)
                        .execution_options(synchronize_session=False)).rowcount
        deal_id = deal.id
        s.commit()
        if not won:
            return None
    with Session(engine) as s:
        deal = s.get(Deal, deal_id)
        return {"id": deal_id, "name": deal.name, "files": files_of(deal_id), "lookups": json.loads(deal.lookups)}


def files_of(deal_id):
    """The files of a deal, one in memory at a time."""
    with Session(engine) as s:
        ids = s.scalars(select(File.id).where(File.deal_id == deal_id).order_by(File.role, File.name)).all()
    for file_id in ids:
        with Session(engine) as s:
            f = s.get(File, file_id)
            item = {"name": f.name, "data": f.data, "role": f.role, "official": f.official} if f else None
        if item:
            yield item


def _mine(deal_id, worker, **values):
    with Session(engine) as s:
        s.execute(update(Deal).where(Deal.id == deal_id, Deal.worker == worker, Deal.status == "running").values(**values))
        s.commit()


def beat(deal_id, worker, stage):
    _mine(deal_id, worker, stage=stage, beat_at=now())


def finish(deal_id, worker, report):
    _mine(deal_id, worker, status="done", stage="Done", report=json.dumps(report), error="",
          headline=report["next_step"]["title"], contradicted=report["counts"]["contradicted"])


def fail(deal_id, worker, message):
    _mine(deal_id, worker, status="failed", stage="Stopped", error=message)


def worker_name():
    return f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"


# ----------------------------------------------------------------- scout
def _key(url):
    return hashlib.sha256(url.split("?utm")[0].rstrip("/").encode()).hexdigest()


def get_thesis(team):
    with Session(engine) as s:
        t = s.get(Thesis, team)
        return {k: getattr(t, k) if t else None for k in ("want", "avoid", "problems", "last_run")}


def set_thesis(team, want, avoid):
    """Saving the thesis also makes it due, so the next idle worker runs it."""
    with Session(engine) as s:
        t = s.get(Thesis, team) or Thesis(team=team)
        t.want, t.avoid, t.last_run = want, avoid, None
        s.add(t)
        s.commit()


def take_scout_turn(every):
    with Session(engine) as s:
        due = or_(Thesis.last_run.is_(None), Thesis.last_run < now() - every)
        t = s.scalar(select(Thesis).where(due, Thesis.want != "").limit(1).with_for_update(skip_locked=True))
        if not t:
            return None
        same = Thesis.last_run.is_(None) if t.last_run is None else Thesis.last_run == t.last_run
        team = t.team
        won = s.execute(update(Thesis).where(Thesis.team == team, same).values(last_run=now())
                        .execution_options(synchronize_session=False)).rowcount
        s.commit()
        return team if won else None


def only_new_leads(team, leads):
    with Session(engine) as s:
        keys = {_key(x["url"]) for x in leads}
        old = set(s.scalars(select(Lead.key).where(Lead.team == team, Lead.key.in_(keys)))) if keys else set()
    out = []
    for x in leads:
        if _key(x["url"]) not in old:
            old.add(_key(x["url"]))
            out.append(x)
    return out


def save_leads(team, leads, problems=""):
    saved = 0
    for x in leads:
        with Session(engine) as s:
            s.add(Lead(id=uuid.uuid4().hex, team=team, key=_key(x["url"]), title=x["title"], url=x["url"], source=x["source"],
                       startup=x["startup"], does=x["does"], why=x["why"][:300], score=x["score"]))
            try:
                s.commit()
                saved += 1
            except IntegrityError:  # another worker saved it first
                s.rollback()
    with Session(engine) as s:
        s.execute(update(Thesis).where(Thesis.team == team).values(problems=problems[:1000]))
        s.commit()
    return saved


def list_leads(team, status="new"):
    with Session(engine) as s:
        rows = s.scalars(select(Lead).where(Lead.team == team, Lead.status == status).order_by(Lead.score.desc(), Lead.found_at.desc()).limit(100)).all()
        s.expunge_all()
        return rows


def mark_lead(team, lead_id, status):
    with Session(engine) as s:
        n = s.execute(update(Lead).where(Lead.id == lead_id, Lead.team == team).values(status=status)).rowcount
        s.commit()
        return bool(n)


# ------------------------------------------------------------- portfolio
def _owned(s, team, deal_id):
    return s.scalar(select(Deal.id).where(Deal.id == deal_id, Deal.team == team))


def save_holding(team, deal_id, **values):
    with Session(engine) as s:
        if not _owned(s, team, deal_id):
            return False
        row = s.get(Holding, deal_id) or Holding(deal_id=deal_id)
        for k, v in values.items():
            setattr(row, k, v)
        s.add(row)
        s.commit()
        return True


def save_update(team, deal_id, month, numbers, note):
    with Session(engine) as s:
        if not _owned(s, team, deal_id):
            return False
        row = s.scalar(select(Update).where(Update.deal_id == deal_id, Update.month == month)) or Update(id=uuid.uuid4().hex, deal_id=deal_id, month=month)
        row.numbers, row.note = json.dumps(numbers), note
        s.add(row)
        s.commit()
        return True


def portfolio(team, deal_id=None):
    """Invested deals with their money and updates, newest update first."""
    with Session(engine) as s:
        where = [Deal.team == team] + ([Deal.id == deal_id] if deal_id else [Deal.decision == "invested"])
        deals = s.execute(select(Deal.id, Deal.name).where(*where).order_by(Deal.name)).all()
        ids = [d.id for d in deals]
        money = {h.deal_id: {"cost": h.cost, "date": h.date, "value": h.value, "value_basis": h.value_basis, "returned": h.returned}
                 for h in s.scalars(select(Holding).where(Holding.deal_id.in_(ids)))}
        updates = {}
        for u in s.scalars(select(Update).where(Update.deal_id.in_(ids)).order_by(Update.month.desc())):
            updates.setdefault(u.deal_id, []).append(json.loads(u.numbers) | {"month": u.month, "note": u.note})
        return [{"id": d.id, "name": d.name, "money": money.get(d.id), "updates": updates.get(d.id, [])} for d in deals]


# -------------------------------------------------------------- startups
def _startup(row):
    return {"sector": "Other", "subsector": ""} | json.loads(row.data) | {"id": row.id, "source": row.source, "deal_id": row.deal_id, "status": row.status, "reason": row.reason,
                                   "demo": row.demo, "seen_at": row.seen_at}


def save_startups(team, items, source, demo=False):
    """Add new startups and fill in known ones. Returns (added, updated)."""
    from .sourcing import key_of
    added = updated = 0
    with Session(engine) as s:
        keys = {key_of(i["name"]) for i in items}
        have = {r.key: r for r in s.scalars(select(Startup).where(Startup.team == team, Startup.key.in_(keys)))}
        for item in items:
            key = key_of(item["name"])
            if not key:
                continue
            clean = {k: v for k, v in item.items() if v not in (None, "")}
            if key in have:
                row = have[key]
                old = json.loads(row.data)
                if old.get("sector") not in (None, "", "Other") and clean.get("sector") == "Other":
                    clean.pop("sector"), clean.pop("subsector", None)
                row.data = json.dumps(old | clean)
                if source not in row.source:
                    row.source = f"{row.source}, {source}"[:200]
                updated += 1
            else:
                row = Startup(id=uuid.uuid4().hex, team=team, key=key, data=json.dumps(clean), source=source[:200], demo=demo)
                s.add(row)
                have[key] = row
                added += 1
        s.commit()
    return added, updated


def close_others(team, names):
    """Only the startups named here stay on the open page."""
    from .sourcing import key_of
    keep = {key_of(n) for n in names}
    with Session(engine) as s:
        for r in s.scalars(select(Startup).where(Startup.team == team, Startup.data.contains('"open"'))):
            if r.key not in keep:
                data = json.loads(r.data)
                data.pop("open", None)
                r.data = json.dumps(data)
        s.commit()


def list_startups(team, status=None):
    with Session(engine) as s:
        where = [Startup.team == team] + ([Startup.status == status] if status else [])
        return [_startup(r) for r in s.scalars(select(Startup).where(*where))]


def get_startup(team, startup_id):
    with Session(engine) as s:
        r = s.scalar(select(Startup).where(Startup.id == startup_id, Startup.team == team))
        return _startup(r) if r else None


def review_startup(team, startup_id, status, reason=""):
    with Session(engine) as s:
        n = s.execute(update(Startup).where(Startup.id == startup_id, Startup.team == team).values(status=status, reason=reason[:300])).rowcount
        s.commit()
        return bool(n)


def forget_startup(team, startup_id):
    with Session(engine) as s:
        r = s.scalar(select(Startup).where(Startup.id == startup_id, Startup.team == team))
        if r:
            for c in s.scalars(select(FounderCheck).where(FounderCheck.startup_id == startup_id, FounderCheck.team == team)):
                s.delete(c)
            s.delete(r)
            s.commit()
        return bool(r)


def link_deal(deal_id, report):
    """After a deck is checked, feed what the records showed back into the queue."""
    from . import sectors
    from .sourcing import key_of, tidy
    with Session(engine) as s:
        deal = s.get(Deal, deal_id)
        if not deal:
            return
        team, name = deal.team, deal.name.removesuffix(" (demo)")
        demo = name != deal.name
    facts = {}
    for f in report["facts"]:
        if f["value"] is not None and f["period"]:
            facts.setdefault(f["key"], {}).setdefault(f["period"], 0)
            facts[f["key"]][f["period"]] += f["value"] if f["key"] == "borrowings" else (f["value"] if not facts[f["key"]][f["period"]] else 0)
    item = {"name": name, "checks": report["counts"]}
    years = sorted(facts.get("revenue", {}))
    if years:
        item["revenue"] = facts["revenue"][years[-1]]
        if len(years) > 1:
            item["prev_revenue"] = facts["revenue"][years[-2]]
        for ours, theirs in (("profit", "profit"), ("debt", "borrowings"), ("cash", "cash")):
            if years[-1] in facts.get(theirs, {}):
                item[ours] = facts[theirs][years[-1]]
    burn = next((c["value"] for c in report["claims"] if c["metric"] == "burn" and c["value"]), None)
    if burn:
        item["burn"] = burn
    if report.get("ask"):
        item["ask"] = report["ask"]
    sells = report.get("sells") or ""
    if sells:
        item["about"] = sells
    with Session(engine) as s:
        known = s.scalar(select(Startup).where(Startup.team == team, Startup.key == key_of(name)))
        old = json.loads(known.data) if known else {}
    if not old.get("sector") or old.get("sector") == "Other":
        item["sector"], item["subsector"] = sectors.classify(sells or report.get("deck_text", ""), name)
        tidy(item)
    save_startups(team, [item], "Deck check", demo=demo)
    with Session(engine) as s:
        s.execute(update(Startup).where(Startup.team == team, Startup.key == key_of(name)).values(deal_id=deal_id))
        s.commit()


# ------------------------------------------------------ profile and news
def get_profile(team):
    with Session(engine) as s:
        p = s.get(Profile, team)
        data = json.loads(p.data) if p else {}
    if "sectors" not in data and config.FOCUS_SECTORS:  # until the team chooses its own in Fund settings
        data["sectors"] = list(config.FOCUS_SECTORS)
    return data


def save_profile(team, data):
    with Session(engine) as s:
        p = s.get(Profile, team) or Profile(team=team)
        p.data = json.dumps(data)
        s.add(p)
        s.commit()


def get_link(team, service):
    """Sign-in tokens for a connected service. Encrypted, so a copied database is no use without SECRET_KEY."""
    with Session(engine) as s:
        row = s.get(Link, (team, service))
        if not row or not row.data:
            return {}
    try:
        return json.loads(_box().decrypt(row.data.encode()))
    except InvalidToken:
        return {}


def save_link(team, service, data):
    with Session(engine) as s:
        row = s.get(Link, (team, service)) or Link(team=team, service=service)
        row.data = _box().encrypt(json.dumps(data).encode()).decode() if data else ""
        s.add(row)
        s.commit()


def _box():
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(config.SECRET_KEY.encode()).digest()))


def claim(team, thing):
    """True only the first time. Two workers can't both get True."""
    with Session(engine) as s:
        s.add(Seen(team=team, key=_key(thing)))
        try:
            s.commit()
            return True
        except IntegrityError:
            s.rollback()
            return False


def unclaim(team, thing):
    with Session(engine) as s:
        s.execute(delete_rows(Seen).where(Seen.team == team, Seen.key == _key(thing)))
        s.commit()


def seen(team, things):
    keys = {_key(t): t for t in things}
    with Session(engine) as s:
        return {keys[k] for k in s.scalars(select(Seen.key).where(Seen.team == team, Seen.key.in_(keys)))} if keys else set()


def save_news(items):
    """items: dicts with title, url, date. Only stories that fit the sector map are kept."""
    from . import sectors
    kept = 0
    for x in items:
        sector, sub = sectors.classify(x["title"] + " " + x.get("summary", ""), x["title"])
        if not sector or not x.get("date"):
            continue
        with Session(engine) as s:
            s.add(News(key=_key(x["url"]), sector=sector, subsector=sub, title=x["title"], url=x["url"], day=x["date"].strftime("%Y-%m-%d")))
            try:
                s.commit()
                kept += 1
            except IntegrityError:
                s.rollback()
    return kept


def news(days=30, limit=1000):
    since = (now() - timedelta(days=days)).strftime("%Y-%m-%d")
    with Session(engine) as s:
        return [{"sector": n.sector, "subsector": n.subsector, "title": n.title, "url": n.url, "day": n.day}
                for n in s.scalars(select(News).where(News.day >= since).order_by(News.day.desc()).limit(limit))]


# -------------------------------------------------------------- outreach
def _contact(r):
    return json.loads(r.data) | {"id": r.id, "kind": r.kind, "email": r.email, "startup_id": r.startup_id, "demo": r.demo}


def save_contact(team, kind, name, email="", startup_id="", demo=False, **data):
    key = (name or email).strip().lower()[:200]
    with Session(engine) as s:
        r = s.scalar(select(Contact).where(Contact.team == team, Contact.kind == kind, Contact.key == key))
        if r:
            r.data = json.dumps(json.loads(r.data) | {k: v for k, v in data.items() if v} | {"name": name})
            r.email, r.startup_id = email or r.email, startup_id or r.startup_id
        else:
            r = Contact(id=uuid.uuid4().hex, team=team, kind=kind, key=key, data=json.dumps(data | {"name": name}), email=email, startup_id=startup_id, demo=demo)
            s.add(r)
        s.commit()
        return r.id


def list_contacts(team, kind=None):
    with Session(engine) as s:
        where = [Contact.team == team] + ([Contact.kind == kind] if kind else [])
        return [_contact(r) for r in s.scalars(select(Contact).where(*where).order_by(Contact.key))]


def get_contact(team, contact_id):
    with Session(engine) as s:
        r = s.scalar(select(Contact).where(Contact.id == contact_id, Contact.team == team))
        return _contact(r) if r else None


def add_draft(team, contact_id, subject, body, step=1):
    with Session(engine) as s:
        d = Draft(id=uuid.uuid4().hex, team=team, contact_id=contact_id, subject=subject[:200], body=body, step=step)
        s.add(d)
        s.commit()
        return d.id


def list_drafts(team, status=None):
    with Session(engine) as s:
        where = [Draft.team == team] + ([Draft.status == status] if status else [])
        rows = s.scalars(select(Draft).where(*where).order_by(Draft.created_at.desc()).limit(300)).all()
        people = {c.id: _contact(c) for c in s.scalars(select(Contact).where(Contact.team == team))}
        return [{"id": d.id, "subject": d.subject, "body": d.body, "status": d.status, "step": d.step, "sent_at": d.sent_at, "contact": people.get(d.contact_id, {})} for d in rows]


def get_draft(team, draft_id):
    return next((d for d in list_drafts(team) if d["id"] == draft_id), None)


def edit_draft(team, draft_id, subject, body):
    with Session(engine) as s:
        n = s.execute(update(Draft).where(Draft.id == draft_id, Draft.team == team, Draft.status == "draft").values(subject=subject[:200], body=body)).rowcount
        s.commit()
        return bool(n)


def move_draft(team, draft_id, old, new, stamp=False):
    """Change a draft's state only if nobody else has already done so."""
    with Session(engine) as s:
        values = {"status": new} | ({"sent_at": now()} if stamp else {})
        n = s.execute(update(Draft).where(Draft.id == draft_id, Draft.team == team, Draft.status == old).values(**values)).rowcount
        s.commit()
        return bool(n)


def sent_since(team, since):
    with Session(engine) as s:
        return s.scalar(select(func.count()).select_from(Draft).where(Draft.team == team, Draft.sent_at >= since)) or 0


def block(team, email):
    with Session(engine) as s:
        s.merge(Blocked(team=team, email=email.strip().lower()[:200]))
        s.commit()


def blocked(team):
    with Session(engine) as s:
        return set(s.scalars(select(Blocked.email).where(Blocked.team == team)))


# -------------------------------------------------------- founder checks
def save_founder_check(team, startup_id, name, report):
    with Session(engine) as s:
        s.add(FounderCheck(id=uuid.uuid4().hex, team=team, startup_id=startup_id, name=name[:120], report=json.dumps(report)))
        s.commit()


def founder_checks(team, startup_id):
    with Session(engine) as s:
        rows = s.scalars(select(FounderCheck).where(FounderCheck.team == team, FounderCheck.startup_id == startup_id).order_by(FounderCheck.made_at.desc()))
        return [json.loads(r.report) | {"id": r.id, "name": r.name, "made_at": r.made_at} for r in rows]


def delete_founder_check(team, check_id):
    with Session(engine) as s:
        r = s.scalar(select(FounderCheck).where(FounderCheck.id == check_id, FounderCheck.team == team))
        if r:
            s.delete(r)
            s.commit()
        return bool(r)


def purge_founder_checks(days):
    with Session(engine) as s:
        for r in s.scalars(select(FounderCheck).where(FounderCheck.made_at < now() - timedelta(days=days))):
            s.delete(r)
        s.commit()


def remove_demo(team):
    with Session(engine) as s:
        for r in s.scalars(select(Startup).where(Startup.team == team, Startup.demo.is_(True))):
            for c in s.scalars(select(FounderCheck).where(FounderCheck.startup_id == r.id)):
                s.delete(c)
            s.delete(r)
        for c in s.scalars(select(Contact).where(Contact.team == team, Contact.demo.is_(True))):
            for d in s.scalars(select(Draft).where(Draft.contact_id == c.id)):
                s.delete(d)
            s.delete(c)
        deals = list(s.scalars(select(Deal.id).where(Deal.team == team, Deal.name.like("%(demo)"))))
        s.commit()
    for d in deals:
        delete(team, d)
