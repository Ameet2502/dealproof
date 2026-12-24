"""Opens an uploaded PDF or Office file in a separate process with a time and memory limit, so a broken
or hostile file can stop only itself, never the website."""
import io
import json
import os
import subprocess
import sys
import threading
import zipfile

from . import config

OPEN_HERE = {".txt", ".md", ".csv"}
_one_at_a_time = threading.Semaphore(1)  # keeps memory use flat however many deals are waiting


def check_zip(data):
    """Office files are zip files. A small one can unpack to gigabytes."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            items = z.infolist()
    except zipfile.BadZipFile as exc:
        raise ValueError("it is damaged, protected by a password, or not really an Office file") from exc
    if len(items) > 10_000 or sum(i.file_size for i in items) > config.MAX_UNPACKED_MB * 1024 * 1024:
        raise ValueError(f"it unpacks to more than {config.MAX_UNPACKED_MB} MB")
    if any(i.filename.lower().endswith((".xml", ".rels")) and i.file_size > 60 * 1024 * 1024 for i in items):
        raise ValueError("one part of it is far too large")


def read(ext, data, deck):
    """Returns (pages of text, a warning or an empty string)."""
    if ext in (".pptx", ".docx", ".xlsx"):
        check_zip(data)
    if ext == ".pdf" and b"%PDF" not in data[:1024]:
        raise ValueError("it is damaged or not really a PDF")
    allowed = ("PATH", "LANG", "LC_ALL", "HOME", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "PYTHONPATH", "TESSDATA_PREFIX")
    env = {k: v for k, v in os.environ.items() if k in allowed}  # no keys or passwords go to the process that opens the file
    env |= {"OMP_THREAD_LIMIT": "1", "PYTHONIOENCODING": "utf-8", "READ_CHILD": "1"}
    with _one_at_a_time:
        try:
            done = subprocess.run([sys.executable, "-m", "dealproof.safe_read", ext, "1" if deck else "0", str(config.READ_SECONDS), str(config.READ_MB), str(config.MAX_PAGES)],
                                  input=data, capture_output=True, timeout=config.READ_SECONDS + 60, cwd=config.ROOT, env=env)
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"it took longer than {config.READ_SECONDS} seconds to read") from exc
    try:
        reply = json.loads(done.stdout.decode("utf-8", "replace").splitlines()[-1])
    except (ValueError, IndexError) as exc:
        raise ValueError("it needs more memory than this server allows, or it is damaged") from exc
    if "error" in reply:
        raise ValueError(reply["error"])
    return reply["pages"], reply["note"]


def child():
    ext, deck, seconds, megabytes, pages = sys.argv[1], sys.argv[2] == "1", *map(int, sys.argv[3:6])
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (megabytes * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (seconds + 50, seconds + 55))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ImportError, ValueError, OSError):
        pass  # Windows has no such limits. The time limit still holds
    from . import ingest
    config.MAX_PAGES = pages
    data = sys.stdin.buffer.read()
    try:
        texts, note = ingest.open_file(ext, data, deck, seconds)
        reply = {"pages": texts, "note": note}
    except ingest.Unreadable as exc:
        reply = {"error": str(exc)}
    except MemoryError:
        reply = {"error": "it needs more memory than this server allows"}
    except Exception as exc:
        reply = {"error": f"could not be opened ({type(exc).__name__})"}
    out = json.dumps(reply).encode()
    sys.stdout.buffer.write(b"\n" + out)
    sys.stdout.buffer.flush()
    os._exit(0)


if __name__ == "__main__":
    child()
