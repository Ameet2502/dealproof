"""What a public server meets: booby-trapped files, oversized uploads, lockouts, lost data."""
import io
import json
import re
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from dealproof import backup, config, ingest, pipeline, safe_read, store, web, worker


def client(code="alpha-code", **extra):
    c = TestClient(web.app, **extra)
    c.__enter__()
    assert c.post("/login", data={"code": code, "who": "Asha"}, follow_redirects=False).status_code == 303
    return c


def zipped(files, base=None):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def pdf(line="", size=(612, 792)):
    from reportlab.pdfgen import canvas
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=size)
    c.setFont("Helvetica", 24)
    c.drawString(100, 700, line)
    c.showPage()
    c.save()
    return out.getvalue()


def test_files_built_to_do_harm_only_stop_themselves(monkeypatch):
    monkeypatch.setattr(config, "READ_SECONDS", 20)
    big = b"\0" * (30 * 1024 * 1024)
    traps = {
        "bomb.docx": zipped({f"word/x{i}.bin": big for i in range(12)}),
        "bomb.xlsx": zipped({"xl/worksheets/sheet1.xml": b"<a>" * (25 * 1024 * 1024)}),
        "laughs.docx": zipped({"[Content_Types].xml": '<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "' + "x" * 1000 + '">' + "".join(f'<!ENTITY {chr(98 + i)} "{("&" + chr(97 + i) + ";") * 10}">' for i in range(9)) + "]><Types>&j;</Types>"}),
        "peek.docx": zipped({"[Content_Types].xml": '<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a SYSTEM "file:///etc/passwd">]><Types>&a;</Types>'}),
        "not-a-pdf.pdf": b"MZ" + b"\x90" * 5000, "cut.pdf": pdf()[:120], "empty.pdf": b"", "empty.pptx": b"", "words.pptx": b"hello",
    }
    for name, data in traps.items():
        begin = time.monotonic()
        with pytest.raises(ingest.Unreadable) as said:
            ingest.read(name, data)
        assert time.monotonic() - begin < 90 and name in str(said.value) and "root:" not in str(said.value), name


def test_a_page_the_size_of_a_house_is_fine():
    pages, _ = ingest.read("wide.pdf", pdf("Revenue of Rs 4 Cr in FY26", (14400, 14400)))
    assert "Revenue" in pages[0].text


def test_a_file_that_never_ends_is_stopped(monkeypatch):
    monkeypatch.setattr(config, "READ_SECONDS", 1)
    real, cut = safe_read.subprocess.run, []

    def impatient(*a, timeout, **k):
        cut.append(timeout)
        return real(*a, timeout=0.05, **k)
    monkeypatch.setattr(safe_read.subprocess, "run", impatient)
    with pytest.raises(ingest.Unreadable, match="longer than"):
        ingest.read("slow.pdf", pdf())
    assert cut == [61]


def test_keys_never_reach_the_process_that_opens_files(monkeypatch):
    seen = {}
    monkeypatch.setenv("LLM_API_KEY", "secret-key")
    real = safe_read.subprocess.run
    monkeypatch.setattr(safe_read.subprocess, "run", lambda *a, **k: seen.update(k["env"]) or real(*a, **k))
    ingest.read("a.pdf", pdf("Revenue of Rs 4 Cr in FY26"))
    assert seen and not any("KEY" in k or "DATABASE" in k or "TEAMS" in k for k in seen)


def test_oversized_uploads_are_refused(monkeypatch):
    monkeypatch.setattr(config, "MAX_DEAL_MB", 1)
    c = client()
    big = b"x" * (3 * 1024 * 1024)
    assert c.post("/deals", files={"deck": ("a.txt", big)}, follow_redirects=False).status_code == 413

    def drip():  # no length given up front
        yield b'--b\r\nContent-Disposition: form-data; name="deck"; filename="a.txt"\r\n\r\n'
        for _ in range(5):
            yield b"x" * (1024 * 1024)
        yield b"\r\n--b--\r\n"
    r = c.post("/deals", content=drip(), headers={"content-type": "multipart/form-data; boundary=b"}, follow_redirects=False)
    assert r.status_code in (400, 413)
    assert c.get("/deals").status_code == 200


def test_strangers_cannot_make_the_server_take_in_files():
    with TestClient(web.app) as c:
        taken = []

        def body():
            for _ in range(50):
                taken.append(1)
                yield b"x" * 1024
        r = c.post("/deals", content=body(), headers={"content-type": "multipart/form-data; boundary=b"}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login"
        assert c.post("/api/deals", files={"deck": ("a.txt", b"x")}).status_code == 401


def test_one_persons_wrong_codes_do_not_lock_out_the_rest(monkeypatch):
    monkeypatch.setattr(config, "BEHIND_PROXY", True)
    web._failures.clear()
    with TestClient(web.app) as c:
        for _ in range(12):
            last = c.post("/login", data={"code": "nope"}, headers={"x-forwarded-for": "9.9.9.9, 10.0.0.1"})
        assert last.status_code == 429
        assert c.post("/login", data={"code": "alpha-code"}, headers={"x-forwarded-for": "8.8.8.8, 10.0.0.1"}, follow_redirects=False).status_code == 303
    web._failures.clear()


def test_full_storage_says_so(monkeypatch):
    c = client()
    monkeypatch.setattr(config, "STORAGE_MB", 1)
    monkeypatch.setattr(store, "stored_mb", lambda: 5)
    r = c.post("/deals", files={"deck": ("a.txt", b"Revenue of Rs 4 Cr in FY26")})
    assert r.status_code == 400 and "storage is full" in r.text


def test_a_backup_brings_everything_back(tmp_path):
    c = client()
    c.post("/demo")
    while worker.work_once("t", None):
        pass
    c.post("/deals", data={"name": "Backed Up"}, files={"deck": ("d.txt", b"Revenue of Rs 4 Cr in FY26. No debt. Team of 12 people")})
    while worker.work_once("t", None):
        pass
    deal = next(d for d in store.list_deals("Alpha")[0] if d.name == "Backed Up")
    c.post(f"/deals/{deal.id}/decision", data={"decision": "tracking", "note": "Call in March"})
    r = c.get("/backup.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    path = tmp_path / "b.zip"
    path.write_bytes(r.content)
    data = json.loads(zipfile.ZipFile(path).read("data.json"))
    assert "Link" not in data and "alpha-code" not in json.dumps(data)
    startups, deals = len(store.list_startups("Alpha")), store.list_deals("Alpha")[1]
    assert backup.load("Alpha", path) <= 1  # nothing is missing, apart from the note that a backup was made
    for d in store.list_deals("Alpha", 1, 500)[0]:
        store.delete("Alpha", d.id)
    with store.Session(store.engine) as s:
        s.execute(store.delete_rows(store.Startup).where(store.Startup.team == "Alpha"))
        s.commit()
    assert store.list_deals("Alpha")[1] == 0
    backup.load("Alpha", path)
    assert (len(store.list_startups("Alpha")), store.list_deals("Alpha")[1]) == (startups, deals)
    back, report, files = store.get_deal("Alpha", deal.id)
    assert back.decision_note == "Call in March" and report["claims"] and files


def test_guests_and_strangers_get_no_backup_or_log():
    with TestClient(web.app) as c:
        assert c.get("/backup.zip", follow_redirects=False).status_code == 303
        c.get("/open/" + web.share_code("look", "alpha-code"))
        assert c.get("/backup.zip").status_code == 403 and c.get("/activity").status_code == 403


def test_the_log_says_who_did_what():
    c = client()
    c.post("/deals", data={"name": "Logged Co"}, files={"deck": ("d.txt", b"Revenue of Rs 4 Cr in FY26")})
    deal = store.list_deals("Alpha")[0][0]
    c.post(f"/deals/{deal.id}/decision", data={"decision": "passed", "note": ""})
    c.post(f"/deals/{deal.id}/delete")
    text = c.get("/activity").text
    for words in ("Asha", "Signed in", "Uploaded a deck", "Changed the decision on a deal: Logged Co", "Deleted a deal"):
        assert words in text, words
    assert "Logged Co" not in client("beta-code").get("/activity").text


def test_health_tells_the_truth(monkeypatch):
    with TestClient(web.app) as c:
        assert c.get("/health").json() == {"ok": True}
        assert c.get("/health?deep=1").json()["database"] is True

        def gone():
            raise OSError("no database")
        monkeypatch.setattr(store, "ping", gone)
        r = c.get("/health?deep=1")
        assert r.status_code == 503 and r.json()["database"] is False and "no database" not in r.text


def test_every_action_has_words_in_the_log():
    shapes = {s for s, _ in web.ACTIONS}
    from dealproof import desk
    for r in [*web.app.routes, *desk.router.routes]:
        if "POST" in (getattr(r, "methods", None) or []) and not r.path.startswith("/api/") and r.path != "/login":
            assert re.sub(r"\{\w+\}", "{id}", r.path) in shapes, r.path


def test_a_slide_made_of_many_pictures_is_read_whole_and_hidden_slides_are_named():
    import shutil
    if not shutil.which("tesseract"):
        pytest.skip("needs Tesseract")
    from PIL import Image, ImageDraw, ImageFont
    from pptx import Presentation
    from pptx.util import Emu
    show = Presentation()
    show.slide_width, show.slide_height = Emu(12192000), Emu(6858000)

    def picture(text, size):
        im = Image.new("RGB", size, "white")
        ImageDraw.Draw(im).text((20, 20), text, fill="black", font=ImageFont.load_default(56))
        out = io.BytesIO()
        im.save(out, "PNG")
        out.seek(0)
        return out
    for hidden in (False, True):
        slide = show.slides.add_slide(show.slide_layouts[6])
        slide.shapes.add_picture(picture("Our traction", (1920, 1080)), 0, 0, width=show.slide_width)
        slide.shapes.add_picture(picture("Revenue Rs 4 Cr in FY26", (1200, 120)), Emu(1000000), Emu(2500000), width=Emu(7620000))
        slide.shapes.add_picture(picture("410 paying customers", (1200, 120)), Emu(1000000), Emu(4500000), width=Emu(7620000))
        if hidden:
            slide._element.set("show", "0")
    out = io.BytesIO()
    show.save(out)
    pages, warnings = ingest.read("d.pptx", out.getvalue())
    assert all(w in pages[0].text for w in ("traction", "Revenue", "410 paying")) and pages[0].picture
    assert "page 2 hidden" in warnings[0]


def test_plans_are_not_claims():
    from datetime import date
    from dealproof.extract import forecast
    today = date(2026, 12, 24)
    for plan in ("ARR run rate, Dec 2027", "18 firms paying by December 2027", "FY28 revenue Rs 9 Cr", "Revenue 2027: $4M", "Target ARR Rs 9 Cr"):
        assert forecast(plan, today), plan
    for fact in ("ARR Rs 2 Cr, Nov 2026", "FY26 revenue Rs 9 Cr", "Revenue 2025: $4M", "FY25 Rs 2 Cr, Dec 2027 Rs 9 Cr", "410 customers"):
        assert not forecast(fact, today), fact


def test_a_rupee_sign_read_as_a_digit_is_not_called_a_lie(monkeypatch):
    from dealproof.schema import Page
    real = ingest.read

    def seen(name, data, role="deck", trust="founder"):
        pages, notes = real(name, data, role, trust)
        return [Page(**p.model_dump() | {"picture": role == "deck"}) for p in pages], notes
    papers = [{"name": "a.txt", "data": b"Plain Private Limited\n(Rs in lakhs)\nParticulars FY26 FY25\nRevenue from operations 1020.0 400.0", "role": "document"}]
    deck = [{"name": "d.txt", "data": b"Revenue Rs 210.2 Cr in FY26", "role": "deck"}]
    assert next(c for c in pipeline.run("Plain", deck + papers)["claims"] if c["metric"] == "revenue")["status"] == "contradicted"
    monkeypatch.setattr(ingest, "read", seen)
    claim = next(c for c in pipeline.run("Plain", deck + papers)["claims"] if c["metric"] == "revenue")
    assert claim["status"] == "not_proven" and "read as a digit" in claim["reason"]


def test_a_host_can_make_the_code_and_start_without_keys(monkeypatch):
    from dealproof import config, llm
    monkeypatch.setenv("TEAMS", "")
    monkeypatch.setenv("TEAM_NAME", "IIC")
    monkeypatch.setenv("TEAM_CODE", "aB3+/long,made:up=")
    assert config.teams() == {"aB3+/long,made:up=": "IIC"}
    monkeypatch.setenv("TEAM_CODE", "short")
    assert config.teams() == {}, "a code that is easy to guess is not used"
    monkeypatch.setenv("LLM_MODEL", "m")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    assert llm.from_env() is None, "a hosted model without its key is off, not broken"
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    assert llm.from_env()
