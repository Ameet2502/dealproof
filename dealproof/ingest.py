"""Turn uploaded files into plain pages of text. Never executes anything in them."""
import csv
import io
import re
import shutil
import subprocess
import time
from pathlib import PurePath

from . import config, safe_read
from .schema import Page

_stop_at = [float("inf")]  # when to stop recognising text in pictures
ALLOWED = {".pdf", ".pptx", ".docx", ".xlsx", ".csv", ".txt", ".md"}


PICTURE = "\u200b"  # marks a page that was read from a picture
HIDDEN = "\u200c"  # marks a slide that is hidden in the slide show


class Unreadable(ValueError):
    pass


_AMOUNT = r"\(?[-+]?\s*(?:Rs\.?|INR|USD|₹|\$|€|£)?\s*\d[\d,.]*\s*(?:%|x|crores?|cr|lakhs?|lacs?|million|mn|bn|[lkm])?\+?\)?"
_CELL = re.compile(rf"\W*(?:{_AMOUNT}|[-\u2013]|nil|n/?a)\W*", re.I)
_GOES_ON = re.compile(r"(?:Rs\b|INR\b|FY\s?'?\d|Cr\b|crore|lakh|[\u20b9$\u20ac\u00a3(]?\s?\d)", re.I)


def _parts(page):
    """The pieces of text on a page, each as [left, right, top, bottom, size, text]. A wide gap starts a new piece."""
    rows = []
    for line in page.extract_text_lines(return_chars=True) or []:
        spaced = any(ch["text"].isspace() for ch in line["chars"])  # when real spaces are there, gaps are only a wide letter setting
        parts, last = [], None
        for ch in line["chars"]:
            if last is not None and ch["x0"] == last["x0"] and ch["x1"] == last["x1"] and ch["text"] == last["text"]:
                continue  # one sign for two letters, such as fi or ti, is listed once for each letter
            size = max(ch["size"], 6)
            if last is None or ch["x0"] - last["x1"] > 1.6 * size:
                parts.append([ch["x0"], ch["x1"], ch["top"], ch["bottom"], ch["size"], ""])
            elif not spaced and ch["x0"] - last["x1"] > 0.15 * ch["size"] and not parts[-1][5].endswith(" "):
                parts[-1][5] += " "
            piece = parts[-1]
            piece[1], piece[2], piece[3], piece[4], piece[5], last = ch["x1"], min(piece[2], ch["top"]), max(piece[3], ch["bottom"]), max(piece[4], ch["size"]), piece[5] + ch["text"], ch
        rows.append([p for p in parts if p[5].strip()])
    return [r for r in rows if r]


def _table(rows, i):
    """How many rows from i on make a table: the same columns, a label first and figures after it."""
    n = 1
    while len(rows[i]) > 1 and i + n < len(rows) and len(rows[i + n]) == len(rows[i]) and all(a[0] < b[1] and b[0] < a[1] for a, b in zip(rows[i], rows[i + n])):
        n += 1
    body = rows[i + 1:i + n]
    labels = sum(bool(re.search(r"[A-Za-z]{3}", re.sub(r"lakhs?|crores?|million", "", r[0][5], flags=re.I))) and not _CELL.fullmatch(r[0][5]) for r in body)
    cells = [bool(_CELL.fullmatch(c[5])) for r in body for c in r[1:]]
    prose = any(re.match(r"[a-z]", r[0][5].strip()) for r in body) or sum(len(c[5].split()) > 2 and not re.search(r"\b20\d\d\b", c[5]) for c in rows[i][1:]) * 2 > len(rows[i]) - 1  # sentences side by side
    return n if body and labels == len(body) and sum(cells) * 2 >= len(cells) and not prose else 0


def _blocks(parts):
    """Pieces that stand under each other, such as the lines of a card or a paragraph."""
    def under(a, b):
        over = min(a[1], b[1]) - max(a[0], b[0])
        return b[2] > a[2] + 0.3 * a[4] and over > 0.3 * min(a[1] - a[0], b[1] - b[0]) and b[2] - a[3] < (1.1 if abs(a[4] - b[4]) < 0.25 * b[4] else 1.8) * max(a[4], b[4])  # a label may stand further from its big number
    below = {i: [j for j, b in enumerate(parts) if under(a, b)] for i, a in enumerate(parts)}
    # only the nearest one under it, and only when neither of them stands over or under two side by side
    near = {i: [j for j in js if not any(j in below[k] for k in js)] for i, js in below.items()}
    above = {}
    for i, js in near.items():
        for j in js:
            above.setdefault(j, []).append(i)
    follows = {i: js[0] for i, js in near.items() if len(js) == 1 and len(above[js[0]]) == 1}
    starts = sorted(set(range(len(parts))) - set(follows.values()), key=lambda i: (round(parts[i][2] / 12), parts[i][0]))
    out = []
    for i in starts:
        chain = [i]
        while chain[-1] in follows:
            chain.append(follows[chain[-1]])
        out.append([parts[k] for k in chain])
    return out


def _joined(block, same=0.08):
    """The lines of a block, with a sentence that runs over several lines put back together."""
    wide, out = max(p[1] - p[0] for p in block), []
    for p in block:
        text, prev = p[5].strip(), out[-1] if out else None
        if prev and abs(prev[4] - p[4]) <= same * p[4] and p[2] - prev[3] < 0.8 * max(p[4], prev[4]) and not re.search(r"(?<!\bRs)(?<!\brs)[.!?:;]$", prev[5]):
            letters = max(len(text), 1)
            first = len(text.split()[0]) * (p[1] - p[0]) / letters
            full = prev[1] - prev[0] + first > 0.93 * wide  # the next word had no room on that line
            if re.match(r"[a-z(&]", text) or (_GOES_ON.match(text) and full) or re.search(r"\b(?:of|in|the|for|at|to|by|and|a|from|with|is|our|than|over|on|stands?|Rs\.?|INR|FY)$|[,\u20b9&=-]$", prev[5]):
                out[-1] = [p[0], p[1], p[2], p[3], p[4], prev[5] + " " + text]
                continue
        elif prev and abs(prev[4] - p[4]) <= same * p[4] and prev[5].endswith(":") and p[2] - prev[3] < 0.8 * max(p[4], prev[4]) and _GOES_ON.match(text):
            out[-1] = [p[0], p[1], p[2], p[3], p[4], prev[5] + " " + text]  # "Customers:" with the number under it
            continue
        out.append([*p[:5], text])
    return [p[5] for p in out]


def _laid_out(rows, same=0.08):
    """The text of a slide in the order a person reads it: tables row by row, cards and columns one after the other."""
    out, loose, i = [], [], 0
    while i < len(rows):
        n = _table(rows, i)
        if n:
            loose.append(["  ".join(c[5].strip() for c in r) for r in rows[i:i + n]])
            i += n
        else:
            loose += [[p] for p in rows[i]]
            i += 1
    parts = [x[0] for x in loose if isinstance(x[0], list)]
    for block in _blocks(parts):
        out += _joined(block, same)
    for x in loose:
        if isinstance(x[0], str):
            out += x
    return "\n".join(out)


def _cells(page):
    return _laid_out(_parts(page))


def _seen(image):
    """Text in a picture, when Tesseract is installed. Most decks exported from design tools are pictures."""
    if not shutil.which("tesseract"):
        return ""
    if time.monotonic() > _stop_at[0]:
        return ""
    image.thumbnail((2600, 2600))
    file = io.BytesIO()
    image.convert("RGB").save(file, "PNG")
    try:
        got = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "11", "tsv"], input=file.getvalue(), capture_output=True, timeout=40)
    except subprocess.TimeoutExpired:
        return ""
    words = []
    for line in got.stdout.decode("utf-8", "replace").splitlines()[1:]:
        cell = line.split("\t")
        if len(cell) == 12 and cell[11].strip() and float(cell[10]) > 20:
            x, y, w, h = map(int, cell[6:10])
            words.append((tuple(cell[2:5]), x, x + w, y, y + h, cell[11].strip()))
    lines = {}
    for key, *word in words:
        lines.setdefault(key, []).append(word)
    rows = []
    for line in lines.values():  # a line's height is the middle one of its words, as one letter can be tall
        tall = sorted(w[3] - w[2] for w in line)[len(line) // 2]
        pieces = []
        for x0, x1, y0, y1, text in sorted(line):
            if pieces and x0 - pieces[-1][1] < 1.6 * max(tall, 6):
                p = pieces[-1]
                p[1], p[2], p[3], p[5] = x1, min(p[2], y0), max(p[3], y1), p[5] + " " + text
            else:
                pieces.append([x0, x1, y0, y1, tall, text])
        rows += pieces
    rows.sort(key=lambda p: (p[2] + p[3]) / 2)
    level = []
    for p in rows:  # pieces at the same height are one row
        if level and abs((level[-1][0][2] + level[-1][0][3]) - (p[2] + p[3])) < 0.8 * min(level[-1][0][4], p[4]):
            level[-1].append(p)
        else:
            level.append([p])
    text = _laid_out([sorted(r) for r in level], 0.45)
    text = re.sub(r"(\d\s*(?:Cr|crores?|lakhs?|lacs?|million))(in|of|from|for|to|as)\b", r"\1 \2", text)
    # a rupee sign can be lost before "3.4 million". People and things are named after the number, money isn't
    text = re.sub(r"(?<![\w.,₹$€£])(\d[\d.,]*\s*(?:million|mn))\b(?!\s+(?:\w+\s+)?(?:users?|customers?|people|downloads|orders|farmers|households|students|visitors|followers|homes|patients|tonnes|kg|units|trees|views|members))", r"₹\1", text, flags=re.I)
    return re.sub(r"(?<![\w.])[%~»](?=\s?\d)", "₹", text)  # the rupee sign is often read as a percent sign, which never stands before a number


def _pdf(data, deck=False):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if len(pdf.pages) > config.MAX_PAGES:
            raise Unreadable(f"more than {config.MAX_PAGES} pages")
        out = []
        for i, page in enumerate(pdf.pages):
            text = (_cells(page) if deck else page.extract_text()) or ""
            if len(text.strip()) < 15 and page.images and i < 40:
                text = PICTURE + _seen(page.to_image(resolution=min(150, 72 * 2600 / max(page.width, page.height, 1))).original)
            out.append(text)
            page.close()  # gives its memory back
        return out


def _pptx(data):
    from PIL import Image
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    pages = []

    def walk(shapes):
        for s in shapes:
            if s.shape_type == MSO_SHAPE_TYPE.GROUP:
                yield from walk(s.shapes)
            else:
                yield s

    show = Presentation(io.BytesIO(data))
    wide = 1920 / (show.slide_width or 1)
    Image.MAX_IMAGE_PIXELS = 30_000_000  # twice this is refused
    for slide in show.slides:
        lines, pictures = [], []
        for shape in walk(slide.shapes):
            if shape.has_text_frame:
                lines += [p.text for p in shape.text_frame.paragraphs]
            if getattr(shape, "has_table", False) and shape.has_table:
                lines += ["  ".join(c.text for c in r.cells) for r in shape.table.rows]
            if hasattr(shape, "image"):
                pictures.append(shape)
        text = "\n".join(lines)
        if len(text.strip()) < 15 and pictures and len(pages) < 40:  # an animated slide is many pictures laid over each other
            sheet = Image.new("RGB", (1920, max(1, min(2600, round(show.slide_height * wide)))), "white")
            for shape in pictures[:80]:
                try:
                    part = Image.open(io.BytesIO(shape.image.blob)).convert("RGBA")
                    part = part.resize((max(1, min(3000, round(shape.width * wide))), max(1, min(3000, round(shape.height * wide)))))
                    sheet.paste(part, (round(shape.left * wide), round(shape.top * wide)), part)
                except (OSError, ValueError, TypeError, Image.DecompressionBombError):
                    pass  # a drawing format that can't be opened
            text += PICTURE + _seen(sheet)
        pages.append(text + (HIDDEN if slide._element.get("show") == "0" else ""))
    return pages


def _docx(data):
    from docx import Document
    doc = Document(io.BytesIO(data))
    lines = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        lines += ["  ".join(c.text for c in r.cells) for r in table.rows]
    return ["\n".join(lines)]


def _xlsx(data):
    from openpyxl import load_workbook
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    pages = []
    for sheet in book.worksheets:
        rows = ["  ".join("" if v is None else str(v) for v in row)
                for row in sheet.iter_rows(values_only=True, max_row=5000)]
        pages.append("\n".join(rows))
    return pages


def _csv(data):
    text = data.decode("utf-8-sig", "replace")
    return ["\n".join("  ".join(row) for row in csv.reader(io.StringIO(text)))]


def open_file(ext, data, deck=False, seconds=None):
    """The text of each page, and a note when time ran out. Runs inside the limited process."""
    begin = time.monotonic()
    _stop_at[0] = begin + seconds if seconds else float("inf")
    texts = _pdf(data, deck) if ext == ".pdf" else {".pptx": _pptx, ".docx": _docx, ".xlsx": _xlsx, ".csv": _csv}.get(ext, lambda d: [d.decode("utf-8", "replace")])(data)
    return texts, "not every picture could be read in time" if time.monotonic() > _stop_at[0] else ""


def read(filename, data, role="deck", trust="founder"):
    """Return (pages, warnings)."""
    ext = PurePath(filename).suffix.lower()
    if ext not in ALLOWED:
        raise Unreadable(f"{filename}: this file type isn't supported")
    if len(data) > config.MAX_FILE_MB * 1024 * 1024:
        raise Unreadable(f"{filename}: larger than {config.MAX_FILE_MB} MB")
    try:
        texts, note = open_file(ext, data) if ext in safe_read.OPEN_HERE else safe_read.read(ext, data, role == "deck")
    except ValueError as exc:
        raise Unreadable(f"{filename}: {exc}") from exc
    except Exception as exc:
        raise Unreadable(f"{filename}: could not be opened ({type(exc).__name__})") from exc
    pages, warnings, read_by_eye, out_of_sight = [], [f"{filename}: {note}"] if note else [], [], []
    for number, text in enumerate(texts, 1):
        text = text.replace("\x00", "")[:400_000]
        seen, hidden, text = PICTURE in text, HIDDEN in text, text.replace(PICTURE, "").replace(HIDDEN, "")
        read_by_eye += [number] if seen and len(text.strip()) >= 15 else []
        out_of_sight += [number] if hidden else []
        if len(text.strip()) < 15:
            warnings.append(f"{filename}, page {number}: little or no readable text (possibly an image). Check it by eye.")
        pages.append(Page(file=filename, number=number, text=text, role=role, trust=trust, picture=seen))
    several = lambda ns: ("page " if len(ns) == 1 else "pages ") + ", ".join(map(str, ns))
    if out_of_sight:
        warnings.insert(0, f"{filename}: {several(out_of_sight)} hidden in the slide show, so an audience never sees {'it' if len(out_of_sight) == 1 else 'them'}.")
    if read_by_eye:
        warnings.append(f"{filename}: {several(read_by_eye)} made of pictures, so text recognition read the words. A ₹ sign can be misread as a digit, so check the figures by eye.")
    return pages, warnings
