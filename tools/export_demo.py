"""Saves the demo as plain web pages for GitHub Pages:  python tools/export_demo.py site
Only invented companies are used. The buttons are switched off, because there is no server."""
import hashlib
import html
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urldefrag

ROOT = Path(__file__).resolve().parent.parent
os.environ.update(TEAMS="Demo Fund:demo", DATABASE_URL=f"sqlite:///{tempfile.mkdtemp()}/demo.db", WORKERS="0", SCOUT_HOURS="0", SECRET_KEY="demo", LLM_MODEL="", TAVILY_API_KEY="", EXA_API_KEY="", BRAVE_API_KEY="", SERPER_API_KEY="", VC_DIGEST_TO="")
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient  # noqa: E402

from dealproof import demo, flow, store, web, worker  # noqa: E402

BANNER = ('<p class="note">This is a demo with invented companies, so the buttons are switched off. '
          'To use it for real, run the app from the GitHub repository.</p>')


def name(url):
    return "index.html" if url == "/" else re.sub(r"[^a-z0-9]+", "-", url.split("?")[0].lower()).strip("-")[:50] + (("-" + hashlib.sha256(url.encode()).hexdigest()[:8]) if "?" in url else "") + ".html"


def main(out):
    out = Path(out)
    shutil.rmtree(out, ignore_errors=True)
    (out / "static").mkdir(parents=True)
    for f in (ROOT / "dealproof" / "static").iterdir():
        if f.suffix in (".css", ".woff2"):
            shutil.copy(f, out / "static")
    with TestClient(web.app) as c:
        c.post("/login", data={"code": "demo"})
        demo.load("Demo Fund")
        while worker.work_once("export", None):
            pass
        for i, s in enumerate(flow.ranked("Demo Fund")[0][:3]):
            store.review_startup("Demo Fund", s["id"], "shortlisted", "Strong numbers")
        flow.run("Demo Fund")
        c.post("/agents/check")
        todo, pages = ["/"], {}
        while todo:
            url = todo.pop()
            if url in pages or url.endswith(".csv"):
                continue
            r = c.get(url)
            assert r.status_code == 200, (url, r.status_code)
            pages[url] = r.text
            for link in re.findall(r'href="(/[^"]*)"', r.text):
                link = urldefrag(html.unescape(link))[0]
                if not link.startswith("/static") and link not in pages and len(pages) < 400:
                    todo.append(link)
    for url, text in pages.items():
        def fix(m):
            link, frag = urldefrag(html.unescape(m[1]))
            return f'href="{name(link) if link in pages else "index.html"}{"#" + frag if frag else ""}"'
        text = re.sub(r'(href|src)="/static/', r'\1="static/', text)
        text = re.sub(r'href="(/[^"]*)"', fix, text)
        text = re.sub(r"<script[^>]*></script>", "", text)
        text = re.sub(r'(<form[^>]*?) (?:method|action)="[^"]*"', r"\1", re.sub(r'(<form[^>]*?) (?:method|action)="[^"]*"', r"\1", text))
        text = re.sub(r"<button(?![^>]*disabled)", '<button type="button" disabled', text)
        text = text.replace('<main id="main">', '<main id="main">' + BANNER, 1)
        assert 'action="/' not in text and 'href="/' not in text, url
        (out / name(url)).write_text(text, encoding="utf-8")
    (out / ".nojekyll").write_text("")
    print(f"{len(pages)} pages saved in {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "site")
