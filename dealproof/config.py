"""Settings, read from environment variables or a .env file."""
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env_file():
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()


def env(name, default=""):
    return os.environ.get(name) or default  # an empty setting counts as not set


DATABASE_URL = env("DATABASE_URL", f"sqlite:///{ROOT / 'dealproof.db'}")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgres://"):]
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgresql://"):]

TEMPORARY = bool(env("RENDER")) and DATABASE_URL.startswith("sqlite")  # a free host wipes its own disk at every restart

COUNTRY_PACK = env("COUNTRY_PACK", "india")
MAX_FILE_MB = int(env("MAX_FILE_MB", "25"))
MAX_PAGES = int(env("MAX_PAGES", "120"))
WORKERS = int(env("WORKERS", "2"))
MAX_DEAL_MB = int(env("MAX_DEAL_MB", "60"))  # everything sent in one go
MAX_UNPACKED_MB = int(env("MAX_UNPACKED_MB", "300"))
READ_SECONDS = int(env("READ_SECONDS", "240"))  # the longest one file may take to open
READ_MB = int(env("READ_MB", "900"))  # address space for opening one file, not real memory
STORAGE_MB = int(env("STORAGE_MB", "0"))  # refuse new files when the database holds this much. 0 is no limit
IDLE_SECONDS = float(env("IDLE_SECONDS", "15"))  # how often an idle worker looks for work left by another machine
FOCUS_SECTORS = [x.strip() for x in env("FOCUS_SECTORS").split(",") if x.strip()]
BEHIND_PROXY = env("BEHIND_PROXY", "0") == "1"  # hosts such as Render pass the visitor's address in a header
SECURE_COOKIES = env("SECURE_COOKIES", "0") == "1"
PUBLIC = env("PUBLIC", "0") == "1"  # anyone sees the startups and first looks. See showcase.py


def _secret():
    """Session signing key. Generated once and kept in a local file if not set."""
    if env("SECRET_KEY"):
        return env("SECRET_KEY")
    path = ROOT / ".secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
        path.chmod(0o600)
    return path.read_text().strip()


SECRET_KEY = _secret()


def teams():
    """TEAMS="alpha:code1,beta:code2" gives each fund its own private workspace."""
    out = {}
    for part in env("TEAMS").split(","):
        if ":" in part:
            name, code = part.split(":", 1)
            if name.strip() and code.strip():
                out[code.strip()] = name.strip()
    if len(env("TEAM_CODE").strip()) >= 12:  # one team, with a code the host made up
        out[env("TEAM_CODE").strip()] = env("TEAM_NAME", "My workspace").strip()
    return out
