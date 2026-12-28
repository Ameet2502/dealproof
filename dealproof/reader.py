"""A small reader that works without an AI service. It tells which kind of claim a line makes from its words, using
weights learnt by tools/train_reader.py. It never reads a number and never judges a claim: other code does that."""
import array
import base64
import json
import math
import re
from pathlib import Path
from zlib import crc32

SIZE = 1 << 14
FILE = Path(__file__).with_name("reader.json")
_MONEY = re.compile(r"(?:₹|\brs\.?|\binr|\$|€|£|\busd)\s*\d[\d,.]*\s*(?:crores?|crs?|lakhs?|lacs?|millions?|mn|bn|billion|thousand|[lkm])?\b|\b\d[\d,.]*\s*(?:crores?|crs?|lakhs?|lacs?)\b", re.I)
_FY = re.compile(r"\bfy\s*'?\d{2,4}(?:\s*[-/]\s*\d{2,4})?|\b20\d\d\s*-\s*\d\d\b", re.I)
_model = None


def plain(text):
    """The line with its figures replaced by what kind of figure they are."""
    t = text.lower().translate({0x2019: "'", 0x2018: "'", 0x2013: "-", 0x2014: "-", 0x2011: "-"})
    t = _FY.sub(" ~fy ", t)
    t = _MONEY.sub(" ~money ", t)
    t = re.sub(r"\d[\d,.]*\s*(?:%|per ?cent\b)", " ~pct ", t)
    t = re.sub(r"\b(?:19|20)\d\d\b", " ~year ", t)
    t = re.sub(r"\d[\d,.]*", " ~num ", t)
    return re.findall(r"~\w+|[a-z]+(?:'[a-z]+)?|[:|+=]", t)


def words(text):
    """What the model looks at: words, pairs, near pairs, and pieces of words, so that "borrowed" and "borrowings" are alike."""
    w, got = ["^"] + plain(text) + ["$"], {}

    def add(kind, x, weight):
        i = crc32(f"{kind}{x}".encode()) % SIZE
        got[i] = got.get(i, 0) + weight
    for i, a in enumerate(w):
        add("w", a, 1.0)
        if i + 1 < len(w):
            add("p", a + " " + w[i + 1], 0.8)
        if i + 2 < len(w):
            add("s", a + " _ " + w[i + 2], 0.4)
        if len(a) > 4 and a[0] != "~":
            add("a", a[:4], 0.6)
            add("a", a[:5], 0.5)
            for j in range(len(a) - 3):
                add("c", a[j:j + 4], 0.2)
    size = math.sqrt(sum(v * v for v in got.values())) or 1
    return {i: v / size for i, v in got.items()}


def load():
    global _model
    if _model is None:
        raw = json.loads(FILE.read_text())
        weights = array.array("b")
        weights.frombytes(base64.b64decode(raw["weights"]))
        _model = (raw["labels"], raw["bias"], raw["step"], weights, raw["size"])
    return _model


def kinds(text):
    """Every kind of claim with how likely it is, the likeliest first. "other" is a line that makes none of them."""
    labels, bias, step, weights, size = load()
    f = words(text)
    scores = [b + step * sum(v * weights[k * size + i] for i, v in f.items()) for k, b in enumerate(bias)]
    top = max(scores)
    odds = [math.exp(s - top) for s in scores]
    return sorted(((o / sum(odds), label) for o, label in zip(odds, labels)), reverse=True)
