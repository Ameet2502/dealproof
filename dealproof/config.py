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

COUNTRY_PACK = env("COUNTRY_PACK", "india")
MAX_FILE_MB = int(env("MAX_FILE_MB", "25"))
MAX_PAGES = int(env("MAX_PAGES", "120"))
WORKERS = int(env("WORKERS", "2"))
SECURE_COOKIES = env("SECURE_COOKIES", "0") == "1"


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
    return out
