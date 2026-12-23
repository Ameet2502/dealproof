"""Turn uploaded files into plain pages of text. Never executes anything in them."""
import csv
import io
from pathlib import PurePath

from . import config
from .schema import Page

ALLOWED = {".pdf", ".pptx", ".docx", ".xlsx", ".csv", ".txt", ".md"}


class Unreadable(ValueError):
    pass


def _pdf(data):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if len(pdf.pages) > config.MAX_PAGES:
            raise Unreadable(f"more than {config.MAX_PAGES} pages")
        return [(page.extract_text() or "") for page in pdf.pages]


def _pptx(data):
    from pptx import Presentation
    pages = []
    for slide in Presentation(io.BytesIO(data)).slides:
        lines = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                lines += [p.text for p in shape.text_frame.paragraphs]
            if getattr(shape, "has_table", False) and shape.has_table:
                lines += ["  ".join(c.text for c in r.cells) for r in shape.table.rows]
        pages.append("\n".join(lines))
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


def read(filename, data, role="deck", trust="founder"):
    """Return (pages, warnings)."""
    ext = PurePath(filename).suffix.lower()
    if ext not in ALLOWED:
        raise Unreadable(f"{filename}: this file type isn't supported")
    if len(data) > config.MAX_FILE_MB * 1024 * 1024:
        raise Unreadable(f"{filename}: larger than {config.MAX_FILE_MB} MB")
    reader = {".pdf": _pdf, ".pptx": _pptx, ".docx": _docx, ".xlsx": _xlsx, ".csv": _csv}.get(
        ext, lambda d: [d.decode("utf-8", "replace")])
    try:
        texts = reader(data)
    except Unreadable:
        raise
    except Exception as exc:
        raise Unreadable(f"{filename}: could not be opened ({type(exc).__name__})") from exc
    pages, warnings = [], []
    for number, text in enumerate(texts, 1):
        text = text.replace("\x00", "")
        if len(text.strip()) < 15:
            warnings.append(f"{filename}, page {number}: little or no readable text (possibly an image). Check it by eye.")
        pages.append(Page(file=filename, number=number, text=text, role=role, trust=trust))
    return pages, warnings
