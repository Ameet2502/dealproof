"""One file with everything a team has stored, and the way back.

    python -m dealproof.backup save  "IIC" backup.zip
    python -m dealproof.backup load  "IIC" backup.zip

Loading only adds what is missing. It never overwrites or deletes."""
import json
import os
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import DateTime, select
from sqlalchemy.orm import Session

from . import store

BY_TEAM = ["Deal", "Startup", "Profile", "Contact", "Draft", "Blocked", "FounderCheck", "Thesis", "Lead", "Seen", "Event"]  # "links" holds connection keys, so it stays out
BY_DEAL = ["Holding", "Update"]


def _row(item, skip=()):
    out = {}
    for c in item.__table__.columns:
        if c.key not in skip:
            v = getattr(item, c.key)
            out[c.key] = v.isoformat() if isinstance(v, datetime) else v
    return out


def make(team, path=None):
    if not path:
        handle, path = tempfile.mkstemp(suffix=".zip", prefix="dealproof-")
        os.close(handle)
    path = Path(path)
    data = {"made_at": store.now().isoformat(), "team": team, "version": 1}
    with Session(store.engine) as s, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in BY_TEAM:
            table = getattr(store, name)
            data[name] = [_row(x) for x in s.scalars(select(table).where(table.team == team))]
        deals = [d["id"] for d in data["Deal"]]
        for name in BY_DEAL:
            table = getattr(store, name)
            data[name] = [_row(x) for d in deals for x in s.scalars(select(table).where(table.deal_id == d))]
        data["File"] = []
        for d in deals:
            for file_id in s.scalars(select(store.File.id).where(store.File.deal_id == d)).all():
                f = s.get(store.File, file_id)
                data["File"].append(_row(f, skip=("data",)))
                z.writestr(f"files/{f.id}", f.data)
                s.expunge(f)  # one file in memory at a time
        z.writestr("data.json", json.dumps(data, ensure_ascii=False))
    return path


def load(team, path):
    """Put a backup back. Returns how many rows were added."""
    store.setup()
    added = 0
    with Session(store.engine) as s, zipfile.ZipFile(path) as z:
        data = json.loads(z.read("data.json"))
        for name in [*BY_TEAM, *BY_DEAL, "File"]:
            table = getattr(store, name)
            keys = [c.key for c in table.__table__.primary_key.columns]
            for row in data.get(name, []):
                if "team" in row:
                    row["team"] = team
                if name == "Event":
                    row.pop("id", None)
                    if s.scalar(select(table.id).where(table.team == team, table.at == datetime.fromisoformat(row["at"]), table.what == row["what"]).limit(1)):
                        continue
                elif s.get(table, tuple(row[k] for k in keys)):
                    continue
                for c in table.__table__.columns:
                    if isinstance(c.type, DateTime) and row.get(c.key):
                        row[c.key] = datetime.fromisoformat(row[c.key])
                if name == "File":
                    row["data"] = z.read(f"files/{row['id']}")
                s.add(table(**row))
                s.flush()
                s.expunge_all()
                added += 1
        s.commit()
    return added


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ("save", "load"):
        raise SystemExit(__doc__)
    act, team, path = sys.argv[1:]
    print(f"Saved to {make(team, path)}" if act == "save" else f"{load(team, path)} rows added")


if __name__ == "__main__":
    main()
