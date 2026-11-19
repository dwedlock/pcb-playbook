"""Assembly sheet for finishing a board by hand (at a microscope, say): an A3 PDF to print.

usage: python assembly_sheet.py --board B [--out sheet.pdf] [--rot 90] [--flag "U3=Redo: rotated in reflow"]

Page 1: the top side drawn about 4x life size: every part's outline and pads, its designator, pin 1 (red dot) or the
cathode (red K). Spots still to place are black, loaded ones grey (progress from the placer's state.json), skipped
ones orange, flagged ones red with the note.
Page 2 on: the parts list: value, manufacturer part number, package, the designators still to place (with a box to
tick) and those already loaded.

--rot turns the drawing (degrees clockwise) to match how the board sits in front of you; 90 is how the bench camera
saw the mother_hat. --flag can be given more than once.
"""
import argparse
import datetime
import json
import math
import os
import re

from bom_index import BomIndex
from placer import pin1, polarity

HERE = os.path.dirname(os.path.abspath(__file__))
MM = 72 / 25.4                      # PDF points per mm
A3 = (297 * MM, 420 * MM)           # portrait (w, h) in points

BLACK, GREY, LIGHT = (0, 0, 0), (0.62, 0.62, 0.62), (0.86, 0.86, 0.86)
NO_PIN1 = re.compile(r"^(H|MH|TP|FID|MP)\d")
RED, ORANGE, BLUE = (0.85, 0.05, 0.05), (0.95, 0.5, 0.0), (0.1, 0.35, 0.8)


class PDF:
    """Just enough PDF: pages of lines, filled polygons, circles and Helvetica text. Standard library only."""

    def __init__(self):
        self.pages = []

    def page(self, w, h):
        self.w, self.h, self.ops = w, h, []
        self.pages.append((w, h, self.ops))

    def _col(self, c, fill):
        self.ops.append("%.3f %.3f %.3f %s" % (c[0], c[1], c[2], "rg" if fill else "RG"))

    def poly(self, pts, stroke=None, fill=None, width=0.5, close=True):
        if len(pts) < 2:
            return
        if fill:
            self._col(fill, True)
        if stroke:
            self._col(stroke, False)
            self.ops.append("%.2f w" % width)
        path = ["%.2f %.2f m" % (pts[0][0], self.h - pts[0][1])]
        path += ["%.2f %.2f l" % (x, self.h - y) for x, y in pts[1:]]
        if close:
            path.append("h")
        self.ops.append(" ".join(path) + " " + ("B" if fill and stroke else "f" if fill else "S"))

    def line(self, a, b, color=BLACK, width=0.5):
        self.poly([a, b], stroke=color, width=width, close=False)

    def circle(self, c, r, stroke=None, fill=None, width=0.5):
        k = 0.5523 * r
        x, y = c[0], self.h - c[1]
        if fill:
            self._col(fill, True)
        if stroke:
            self._col(stroke, False)
            self.ops.append("%.2f w" % width)
        self.ops.append(
            "%.2f %.2f m %.2f %.2f %.2f %.2f %.2f %.2f c %.2f %.2f %.2f %.2f %.2f %.2f c "
            "%.2f %.2f %.2f %.2f %.2f %.2f c %.2f %.2f %.2f %.2f %.2f %.2f c %s"
            % (x + r, y, x + r, y + k, x + k, y + r, x, y + r, x - k, y + r, x - r, y + k, x - r, y,
               x - r, y - k, x - k, y - r, x, y - r, x + k, y - r, x + r, y - k, x + r, y,
               "B" if fill and stroke else "f" if fill else "S"))

    @staticmethod
    def width(s, size):
        return 0.58 * size * len(s)              # Helvetica, near enough for layout

    def text(self, xy, s, size=8, color=BLACK, bold=False, align="left"):
        x = xy[0] - (self.width(s, size) / 2 if align == "center" else self.width(s, size) if align == "right" else 0)
        raw = s.encode("latin-1", "replace").decode("latin-1")
        raw = raw.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self._col(color, True)
        self.ops.append("BT /%s %.1f Tf %.2f %.2f Td (%s) Tj ET" % ("F2" if bold else "F1", size, x, self.h - xy[1], raw))

    def save(self, path):
        objs = {1: "<< /Type /Catalog /Pages 2 0 R >>",
                3: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                4: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"}
        kids = []
        n = 5
        for w, h, ops in self.pages:
            stream = "\n".join(ops).encode("latin-1", "replace")
            objs[n] = (b"<< /Length %d >>\nstream\n" % len(stream)) + stream + b"\nendstream"
            objs[n + 1] = ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.1f %.1f] /Contents %d 0 R "
                           "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>" % (w, h, n))
            kids.append(n + 1)
            n += 2
        objs[2] = "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % k for k in kids), len(kids))
        out = bytearray(b"%PDF-1.4\n")
        offsets = {}
        for i in sorted(objs):
            offsets[i] = len(out)
            body = objs[i] if isinstance(objs[i], bytes) else objs[i].encode("latin-1")
            out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
        xref = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (max(objs) + 1)
        out += b"".join(b"%010d 00000 n \n" % offsets[i] for i in range(1, max(objs) + 1))
        out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (max(objs) + 1, xref)
        with open(path, "wb") as f:
            f.write(out)


def package(fp):
    m = re.search(r"(?<!\d)(0201|0402|0603|0805|1206|1210|1812|2010|2512)(?!\d)", fp)
    if m:
        return m.group(1)
    fp = re.sub(r"^(Texas|ublox|Infineon|Fuse|L|D|C|R|JST)_", "", fp)
    return fp.split("_")[0][:22]


def board_page(pdf, model, index, state, flags, rot, name):
    W, H = A3[1], A3[0]                                   # landscape
    pdf.page(W, H)
    x0, y0, x1, y1 = model["bbox"]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    a = math.radians(rot)

    def turn(x, y):                                       # model mm -> turned mm about the board centre (clockwise)
        dx, dy = x - cx, y - cy
        return dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)

    corners = [turn(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    bw = max(c[0] for c in corners) - min(c[0] for c in corners)
    bh = max(c[1] for c in corners) - min(c[1] for c in corners)
    top, bottom, side = 30 * MM, 18 * MM, 14 * MM
    s = min((W - 2 * side) / bw, (H - top - bottom) / bh)  # points per mm on paper
    ox, oy = W / 2, top + (H - top - bottom) / 2

    def P(x, y):
        tx, ty = turn(x, y)
        return ox + tx * s, oy + ty * s

    placed, skipped = set(state.get("placed", [])), set(state.get("skipped", []))
    dnp = {r for ln in index.lines for r in ln["dnp"]}
    to_place = {r for ln in index.lines for r in ln["refs"]} - placed - dnp

    for pl in model["outline"]:
        pdf.poly([P(*q) for q in pl], stroke=BLUE, width=1.0, close=False)
    for h in model["holes"]:
        c = P(h["x"], h["y"])
        pdf.circle(c, h["pad_d"] / 2 * s, stroke=GREY, fill=LIGHT, width=0.4)
        pdf.circle(c, h["d"] / 2 * s, fill=(1, 1, 1))

    def status(ref):
        if ref in flags:
            return RED, 0.9
        if ref in skipped:
            return ORANGE, 0.8
        if ref in to_place:
            return BLACK, 0.6
        return GREY, 0.3

    parts = [p for p in model["parts"] if p["side"] == "top" and p["pads"]]
    for p in parts:                                       # pads first, then outlines and labels on top
        for pad in p["pads"]:
            hw, hh, pa = pad["w"] / 2, pad["h"] / 2, math.radians(pad.get("rot", 0))
            pts = [(pad["x"] + dx * math.cos(pa) + dy * math.sin(pa), pad["y"] - dx * math.sin(pa) + dy * math.cos(pa))
                   for dx, dy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
            if pad["type"] == "thru_hole" and pad["shape"] == "circle":
                pdf.circle(P(pad["x"], pad["y"]), hw * s, fill=LIGHT)
            else:
                pdf.poly([P(*q) for q in pts], fill=LIGHT)
            if pad.get("drill"):
                pdf.circle(P(pad["x"], pad["y"]), pad["drill"] / 2 * s, fill=(1, 1, 1))
    for p in parts:
        color, width = status(p["ref"])
        outline = [pl for pl in (p["fab"] or p["courtyard"]) if len(pl) >= 2]
        for pl in outline:
            pdf.poly([P(*q) for q in pl], stroke=color, width=width, close=False)
        kind, _ = polarity(p)
        p1 = pin1(p)
        if NO_PIN1.match(p["ref"]):                       # mounting holes, test pads, fiducials: no pin 1
            kind = "none"
        if kind != "none" and p1:
            r = min(3.0, max(1.6, min(p1["w"], p1["h"]) * s * 0.35))
            c = P(p1["x"], p1["y"])
            pdf.circle(c, r, fill=RED)
            if kind == "cathode":
                pdf.text((c[0] + r + 1, c[1] + 2.5), "K", 7, RED, bold=True)
        xs = [q[0] for pl in outline for q in pl] or [p["x"]]
        ys = [q[1] for pl in outline for q in pl] or [p["y"]]
        span = min(max(xs) - min(xs), max(ys) - min(ys)) * s
        size = max(4.2, min(9.0, span * 0.42, (max(xs) - min(xs) + max(ys) - min(ys)) * s * 0.9 / max(2, len(p["ref"]))))
        c = P(p["x"], p["y"])
        pdf.text((c[0], c[1] + size * 0.35), p["ref"], size, color, bold=p["ref"] in to_place, align="center")

    # title block, legend, scale bar
    n_place = len(to_place)
    pdf.text((side, 12 * MM), f"{name}: assembly sheet, top side", 18, BLACK, bold=True)
    pdf.text((side, 19 * MM), f"{datetime.date.today():%Y-%m-%d}.  Drawn {s / MM:.1f}x life size, turned {rot} deg "
             f"clockwise from the CAD layout{' (as the bench camera sees it)' if rot else ''}.", 9)
    pdf.text((side, 24 * MM), f"To place: {n_place} (black, bold).  Loaded: {len(placed)} (grey).  "
             f"Skipped: {len(skipped)} (orange).  Not fitted: {len(dnp)}.", 9)
    lx = W - side - 115 * MM
    pdf.circle((lx, 13 * MM), 2.2, fill=RED)
    pdf.text((lx + 4, 14.2 * MM), "pin 1 (ICs, connectors, polarised caps)", 8)
    pdf.text((lx - 1.5, 19.5 * MM), "K", 8, RED, bold=True)
    pdf.text((lx + 4, 19.5 * MM), "cathode end (diodes, LEDs: the band)", 8)
    pdf.text((lx + 4, 24.5 * MM), "no dot: either way round", 8)
    for i, (ref, note) in enumerate(sorted(flags.items())):
        pdf.text((W / 2 - 40 * MM, 13 * MM + 5 * MM * i), f"{ref}: {note}", 10, RED, bold=True)
    by = H - 9 * MM
    pdf.line((side, by), (side + 10 * s, by), BLACK, 1.2)
    pdf.text((side + 10 * s + 3, by + 3), "10 mm on the board", 8)


def list_pages(pdf, index, state, flags, name):
    W, H = A3
    placed, skipped = set(state.get("placed", [])), set(state.get("skipped", []))
    rows = []
    for ln in index.lines:
        refs = ln["refs"]
        todo = [r for r in refs if (r not in placed or r in flags) and r not in ln["dnp"]]
        done = [r for r in refs if r in placed and r not in flags]
        rows.append((not todo, ln, todo, done, [r for r in refs if r in ln["dnp"]]))
    rows.sort(key=lambda r: r[0])                         # lines with spots to place first
    cols = [(14 * MM, "Value"), (52 * MM, "Manufacturer part number"), (108 * MM, "Package"),
            (136 * MM, "To place (tick when done)"), (232 * MM, "Loaded / not fitted")]
    size, lead = 8.0, 10.5

    def wrap(words, width):
        lines, cur = [], ""
        for wd in words:
            if cur and PDF.width(cur + ", " + wd, size) > width:
                lines.append(cur + ",")
                cur = wd
            else:
                cur = cur + ", " + wd if cur else wd
        return lines + ([cur] if cur else [])

    def new_page(first):
        pdf.page(W, H)
        pdf.text((14 * MM, 14 * MM), f"{name}: parts list" + ("" if first else " (continued)"), 16, BLACK, bold=True)
        if first:
            pdf.text((14 * MM, 20 * MM), "Black, bold designators still to place; grey are loaded. "
                     "Pin 1 and cathode marks are on the board page.", 9)
        y = 30 * MM
        for x, head in cols:
            pdf.text((x, y), head, 9, BLACK, bold=True)
        pdf.line((14 * MM, y + 2.5), (W - 14 * MM, y + 2.5), BLACK, 0.8)
        return y + lead + 2

    y = new_page(True)
    for all_done, ln, todo, done, dnp in rows:
        todo_txt = [f"{r} (!)" if r in flags else (f"{r} (skipped)" if r in skipped else r) for r in todo]
        right = done + [f"{r} DNP" for r in dnp]
        mpn = [ln["mpn"] or "-"]
        left_lines = wrap(todo_txt, 92 * MM)
        right_lines = wrap(right, 50 * MM)
        n = max(1, len(left_lines), len(right_lines), len(mpn))
        if y + n * lead > H - 14 * MM:
            y = new_page(False)
        color = GREY if all_done else BLACK
        value = ln["value"]
        while PDF.width(value, size) * (1.0 if all_done else 1.1) > cols[1][0] - cols[0][0] - 6 and len(value) > 4:
            value = value[:-2] + "."
        pdf.text((cols[0][0], y), value, size, color, bold=not all_done)
        for i, m in enumerate(mpn):
            pdf.text((cols[1][0], y + i * lead), m[:34], size, color)
        pdf.text((cols[2][0], y), package(ln["footprint"]), size, color)
        for i, t in enumerate(left_lines):
            if i == 0:
                pdf.poly([(cols[3][0] - 9, y - 7), (cols[3][0] - 2, y - 7), (cols[3][0] - 2, y), (cols[3][0] - 9, y)],
                         stroke=BLACK, width=0.6)
            flagged = any(f in t for f in flags)
            pdf.text((cols[3][0], y + i * lead), t, size, RED if flagged else BLACK, bold=True)
        for i, t in enumerate(right_lines):
            pdf.text((cols[4][0], y + i * lead), t, size, GREY)
        y += n * lead + 2.5
        pdf.line((14 * MM, y - lead + 4), (W - 14 * MM, y - lead + 4), LIGHT, 0.4)
    for ref, note in sorted(flags.items()):
        y += 4
        pdf.text((14 * MM, y), f"(!) {ref}: {note}", 9, RED, bold=True)
        y += lead


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True, help="name under boards/ or a folder with model.json + index.json")
    ap.add_argument("--out", help="PDF to write (default boards/<name>/assembly_sheet.pdf)")
    ap.add_argument("--rot", type=int, default=0, choices=[0, 90, 180, 270], help="turn the drawing clockwise")
    ap.add_argument("--state", help="progress file (default boards/<name>/state.json; none = nothing loaded)")
    ap.add_argument("--flag", action="append", default=[], help='"REF=note", shown in red (e.g. a part to rework)')
    a = ap.parse_args()
    bdir = a.board if os.path.isdir(a.board) else os.path.join(HERE, "boards", a.board)
    name = os.path.basename(os.path.normpath(bdir))
    model = json.load(open(os.path.join(bdir, "model.json"), encoding="utf-8"))
    index = BomIndex(os.path.join(bdir, "index.json"))
    sp = a.state or os.path.join(bdir, "state.json")
    state = json.load(open(sp, encoding="utf-8-sig")) if os.path.exists(sp) else {}
    flags = dict(f.split("=", 1) if "=" in f else (f, "check this part") for f in a.flag)
    pdf = PDF()
    board_page(pdf, model, index, state, flags, a.rot, name)
    list_pages(pdf, index, state, flags, name)
    out = a.out or os.path.join(bdir, "assembly_sheet.pdf")
    pdf.save(out)
    print(f"{out}: {len(pdf.pages)} A3 pages")


if __name__ == "__main__":
    main()
