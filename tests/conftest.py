import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "samples")]
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")
os.environ.update(TEAMS="Alpha:alpha-code,Beta:beta-code", WORKERS="0", SECRET_KEY="test", LLM_MODEL="", LLM_BASE_URL="", SCOUT_HOURS="0", VC_DAILY="0")
