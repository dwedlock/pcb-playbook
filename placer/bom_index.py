"""Match decoded packet barcode text to a BOM line in parts_index.json."""
import json
import re

# zxing shows ISO 15434 separators as control pictures (U+241D etc.)
SPLIT = re.compile(r"<[A-Z]{2,3}>|[\x00-\x1f\u2400-\u241f\s,;:{}\"'\[\]()]+")
DI = re.compile(r"^(\d{0,2}[A-Z])")


class BomIndex:
    def __init__(self, path):
        data = json.load(open(path))
        self.lines = [ln for ln in data["lines"] if ln.get("placeable")]
        self.by_ref = {r: i for i, ln in enumerate(self.lines) for r in ln["refs"]}

    def match(self, text):
        """Return (line index, alias, score) or None."""
        up = text.upper()
        fields = [f for f in SPLIT.split(up) if f]
        cands = set(fields)
        for f in fields:
            m = DI.match(f)
            if m and len(f) > len(m.group(1)) + 3:
                cands.add(f[len(m.group(1)):])
        best = None
        for i, ln in enumerate(self.lines):
            for a in ln["aliases"]:
                score = 0
                if a in cands:
                    score = 100 + len(a)
                elif len(a) >= 8 and re.search(r"[A-Z]", a) and a in up:
                    score = len(a)
                if score and (best is None or score > best[2]):
                    best = (i, a, score)
        return best

    def search(self, query):
        """Typed lookup: a ref (C42) or part of a value or MPN. Returns (line, ref)."""
        q = query.strip().upper()
        if not q:
            return None
        if q in self.by_ref:
            return self.by_ref[q], q
        for i, ln in enumerate(self.lines):
            if q in ln["mpn"].upper() or any(q in a for a in ln["aliases"]):
                return i, None
        for i, ln in enumerate(self.lines):
            if q in ln["value"].upper().replace(" ", "") or q in ln["value"].upper():
                return i, None
        return None
