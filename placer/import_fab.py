"""Build the placer's board model from fabrication outputs, for any CAD tool.

Inputs (all are what a board house or assembler gets):
  --pnp     pick-and-place / centroid / CPL file (CSV, or whitespace text):
            designator, X, Y, rotation, side, and package/value if present
  --drill   Excellon drill file(s) (plated; NPTH files are read but not used
            for the lock, they have no copper ring)
  --outline Gerber board outline / profile (optional; else the drill and
            part extents are used)
  --copper  top copper Gerber (optional): exact pad ring sizes at the holes
  --paste   top paste Gerber (optional): pad shapes, so parts get a box

There are no pin numbers in fab files, so the placer shows where a part goes
but cannot mark pin 1: it says to check pin 1 against the silkscreen.

Coordinates come out in mm, top view, y down (the model's convention).

usage: python import_fab.py out.json --pnp pos.csv --drill PTH.drl [--drill NPTH.drl]
                            [--outline edge.gm1] [--copper top.gtl] [--paste top.gtp]
                            [--units mm|mil|in]
"""
import argparse
import csv
import io
import json
import math
import re

# ---------------- pick and place ----------------

COLS = {
    "ref": ["designator", "ref", "refdes", "reference", "ref des", "part", "name", "component"],
    "x": ["mid x", "posx", "center-x(mm)", "center-x", "centerx", "x", "x (mm)", "x(mm)", "ref x", "pos x", "loc x"],
    "y": ["mid y", "posy", "center-y(mm)", "center-y", "centery", "y", "y (mm)", "y(mm)", "ref y", "pos y", "loc y"],
    "rot": ["rotation", "rot", "angle", "orientation", "rotate"],
    "side": ["layer", "side", "tb", "top/bottom", "mirror"],
    "package": ["package", "footprint", "pattern", "case", "pcb footprint"],
    "value": ["value", "val", "comment", "description", "part number", "mpn"],
}
NUM = re.compile(r"^\s*(-?\d+(?:\.\d*)?|-?\.\d+)\s*(mm|mil|mils|in|inch)?\s*$", re.I)


def _num(s, default_unit):
    m = NUM.match(s or "")
    if not m:
        return None
    v = float(m.group(1))
    u = (m.group(2) or default_unit).lower()
    return v * {"mm": 1.0, "mil": 0.0254, "mils": 0.0254, "in": 25.4, "inch": 25.4}[u]


def read_pnp(path, units="mm"):
    text = open(path, encoding="utf-8-sig", errors="replace").read()
    lines = [ln for ln in text.splitlines() if ln.strip()]
    # find the header row: the first one naming a designator and an x column
    header_i, delim = None, ","
    for i, ln in enumerate(lines[:60]):
        for d in (",", ";", "\t"):
            cells = [c.strip().strip('"').lower() for c in ln.split(d)]
            if any(c in COLS["ref"] for c in cells) and any(c in COLS["x"] for c in cells):
                header_i, delim = i, d
                break
        if header_i is not None:
            break
    rows = []
    if header_i is None:
        # Eagle .mnt style: name x y rot value package, whitespace separated
        for ln in lines:
            t = ln.split()
            if len(t) >= 4 and _num(t[1], units) is not None:
                rows.append({"ref": t[0], "x": t[1], "y": t[2], "rot": t[3],
                             "value": t[4] if len(t) > 4 else "", "package": t[5] if len(t) > 5 else "", "side": "top"})
    else:
        reader = csv.reader(io.StringIO("\n".join(lines[header_i:])), delimiter=delim)
        head = [c.strip().lower() for c in next(reader)]
        idx = {}
        for key, names in COLS.items():
            for n in names:
                if n in head:
                    idx[key] = head.index(n)
                    break
        for cells in reader:
            if len(cells) < len(head) // 2:
                continue
            rows.append({k: cells[i].strip() if i < len(cells) else "" for k, i in idx.items()})
    parts = []
    for r in rows:
        x, y = _num(r.get("x"), units), _num(r.get("y"), units)
        if x is None or y is None or not r.get("ref"):
            continue
        rot = _num(r.get("rot"), "mm") or 0.0
        side = (r.get("side") or "top").strip().lower()
        side = "bottom" if side.startswith(("b", "bot")) or side in ("yes", "mirrored") else "top"
        parts.append({"ref": r["ref"].strip('"'), "x": x, "y": y, "rot": rot, "side": side,
                      "package": r.get("package", ""), "value": r.get("value", "")})
    return parts

# ---------------- Excellon ----------------


def read_excellon(path):
    """[(x, y, d, plated)] in mm, y up."""
    metric, lz, fmt = True, True, None
    tools, cur, out = {}, None, []
    plated = "NPTH" not in path.upper() and "NON_PLATED" not in path.upper()
    in_header = True
    for raw in open(path, encoding="utf-8", errors="replace"):
        ln = raw.strip()
        u = ln.upper()
        if "NONPLATED" in u.replace("-", "").replace("_", "") or "TF.FILEFUNCTION,NONPLATED" in u:
            plated = False
        m = re.search(r"FILE_FORMAT=(\d):(\d)", u)
        if m:
            fmt = (int(m.group(1)), int(m.group(2)))
        if ln.startswith(";") or not ln:
            continue
        if u.startswith("METRIC"):
            metric = True
            lz = "TZ" not in u
        elif u.startswith("INCH"):
            metric = False
            lz = "TZ" not in u
        m = re.match(r"T(\d+)(?:F\d+)?(?:S\d+)?C([\d.]+)", u)
        if m and in_header:
            tools[int(m.group(1))] = float(m.group(2))
            continue
        if u in ("%", "M95"):
            in_header = False
            continue
        m = re.match(r"^T(\d+)$", u)
        if m:
            cur = int(m.group(1))
            in_header = False
            continue
        if "G85" in u or u.startswith(("G00", "M15", "M16", "G01")):
            continue        # slots / routing
        m = re.match(r"^X([+-]?[\d.]+)?Y([+-]?[\d.]+)?$", u)
        if m and cur in tools:
            def conv(s):
                if "." in s:
                    v = float(s)
                else:
                    ip, dp = fmt or ((3, 3) if metric else (2, 4))
                    neg = s.startswith("-")
                    digits = s.lstrip("+-")
                    digits = digits.ljust(ip + dp, "0") if lz else digits.rjust(ip + dp, "0")
                    v = float(digits[:ip] + "." + digits[ip:]) * (-1 if neg else 1)
                return v if metric else v * 25.4
            x = conv(m.group(1)) if m.group(1) else (out[-1][0] if out else 0.0)
            y = conv(m.group(2)) if m.group(2) else (out[-1][1] if out else 0.0)
            d = tools[cur] if metric else tools[cur] * 25.4
            out.append((x, y, d, plated))
    return out

# ---------------- Gerber ----------------


def _eval(expr, vals):
    e = re.sub(r"\$(\d+)", lambda m: repr(vals.get(int(m.group(1)), 0.0)), expr).replace("x", "*").replace("X", "*")
    if not re.fullmatch(r"[\d.+\-*/() ]+", e):
        return 0.0
    try:
        return float(eval(e, {"__builtins__": {}}))
    except Exception:
        return 0.0


def _macro_bbox(body, params):
    """Rough bbox (w, h) of an aperture macro with these parameters."""
    vals = {i + 1: p for i, p in enumerate(params)}
    xs, ys = [], []
    for prim in body:
        prim = prim.strip()
        if not prim or prim.startswith("0") or "=" in prim:
            continue
        f = [_eval(t, vals) for t in prim.split(",")]
        code = int(f[0]) if f else -1
        if code == 1 and len(f) >= 5:              # circle: exp, d, x, y
            r = f[2] / 2
            xs += [f[3] - r, f[3] + r]
            ys += [f[4] - r, f[4] + r]
        elif code == 4 and len(f) >= 4:            # outline: exp, n, x0, y0, ...
            n = int(f[2])
            pts = f[3:3 + 2 * (n + 1)]
            xs += pts[0::2]
            ys += pts[1::2]
        elif code in (20, 2) and len(f) >= 7:      # vector line: exp, w, x1, y1, x2, y2
            w = f[2] / 2
            xs += [f[3] - w, f[3] + w, f[5] - w, f[5] + w]
            ys += [f[4] - w, f[4] + w, f[6] - w, f[6] + w]
        elif code == 21 and len(f) >= 6:           # centre rect: exp, w, h, x, y
            xs += [f[4] - f[2] / 2, f[4] + f[2] / 2]
            ys += [f[5] - f[3] / 2, f[5] + f[3] / 2]
    if not xs:
        return 0.5, 0.5
    return max(xs) - min(xs), max(ys) - min(ys)


def read_gerber(path):
    """Returns (segments, flashes): segments [(x0,y0,x1,y1)] of D01 draws and
    arcs, flashes [(x, y, w, h)] for D03 flashes and G36/G37 regions; mm, y up."""
    text = open(path, encoding="utf-8", errors="replace").read()
    scale, ix, dx = 1.0, 4, 6
    m = re.search(r"%FSLAX(\d)(\d)Y(\d)(\d)\*%", text)
    if m:
        ix, dx = int(m.group(1)), int(m.group(2))
    if "%MOIN*%" in text:
        scale = 25.4
    macros = {}
    for m in re.finditer(r"%AM([^*]+)\*(.*?)%", text, re.S):
        macros[m.group(1)] = [p for p in m.group(2).split("*")]
    aps = {}
    for m in re.finditer(r"%ADD(\d+)([A-Za-z_][\w.$]*)(?:,([^*]*))?\*%", text):
        name, params = m.group(2), [float(v) for v in (m.group(3) or "").split("X") if v.strip()]
        if name == "C":
            w = h = params[0] if params else 0.1
        elif name in ("R", "O"):
            w, h = (params + [0.1, 0.1])[:2]
        elif name == "P":
            w = h = params[0] if params else 0.1
        elif name in macros:
            w, h = _macro_bbox(macros[name], params)
        else:
            w = h = 0.5
        aps[int(m.group(1))] = (w * scale, h * scale)
    body = re.sub(r"%[^%]*%", "", text)
    x = y = 0.0
    # arcs are read as multi-quadrant (G75), which every current CAD tool writes
    mode, cur_ap, region = "G01", None, None
    segs, flashes = [], []

    def coord(s):
        neg = s.startswith("-")
        digits = s.lstrip("+-").rjust(ix + dx, "0")
        return float(digits[:-dx] + "." + digits[-dx:]) * (-1 if neg else 1) * scale

    for cmd in body.split("*"):
        cmd = cmd.strip()
        if not cmd or cmd.startswith("G04"):
            continue
        for g in re.findall(r"G0?([0-3]|36|37)(?!\d)", cmd):
            g = int(g)
            if g in (1, 2, 3):
                mode = f"G0{g}"
            elif g == 36:
                region = []
            elif g == 37 and region is not None:
                if region:
                    xs = [p[0] for p in region]
                    ys = [p[1] for p in region]
                    flashes.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)))
                region = None
        m = re.search(r"D(\d+)$", cmd)
        dcode = int(m.group(1)) if m else None
        if dcode is not None and dcode >= 10:
            cur_ap = dcode
            continue
        mx = re.search(r"X([+-]?\d+)", cmd)
        my = re.search(r"Y([+-]?\d+)", cmd)
        mi = re.search(r"I([+-]?\d+)", cmd)
        mj = re.search(r"J([+-]?\d+)", cmd)
        nx = coord(mx.group(1)) if mx else x
        ny = coord(my.group(1)) if my else y
        if dcode == 1 or (dcode is None and (mx or my) and region is not None):
            if mode == "G01":
                if region is None:
                    segs.append((x, y, nx, ny))
                else:
                    region.append((nx, ny))
            else:
                ci = coord(mi.group(1)) if mi else 0.0
                cj = coord(mj.group(1)) if mj else 0.0
                cx, cy = x + ci, y + cj
                a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                r = math.hypot(x - cx, y - cy)
                if mode == "G02":
                    while a1 >= a0:
                        a1 -= 2 * math.pi
                else:
                    while a1 <= a0:
                        a1 += 2 * math.pi
                prev = (x, y)
                for k in range(1, 17):
                    a = a0 + (a1 - a0) * k / 16
                    q = (cx + r * math.cos(a), cy + r * math.sin(a))
                    if region is None:
                        segs.append((prev[0], prev[1], q[0], q[1]))
                    else:
                        region.append(q)
                    prev = q
            if region is not None and not region:
                region.append((x, y))
        elif dcode == 2 and region is not None:
            region.append((nx, ny))
        elif dcode == 3 and cur_ap in aps:
            w, h = aps[cur_ap]
            flashes.append((nx, ny, w, h))
        x, y = nx, ny
    return segs, flashes

# ---------------- package size guesses ----------------

METRIC_CODE = {"0402": (0.4, 0.2), "0603": (0.6, 0.3), "1005": (1.0, 0.5), "1608": (1.6, 0.8), "2012": (2.0, 1.25),
               "3216": (3.2, 1.6), "3225": (3.2, 2.5), "4532": (4.5, 3.2), "5025": (5.0, 2.5), "6332": (6.3, 3.2)}
IMPERIAL = {"0201": "0603", "0402": "1005", "0603": "1608", "0805": "2012", "1206": "3216", "1210": "3225",
            "1812": "4532", "2010": "5025", "2512": "6332"}
NAMED = {"SOT-23": (2.9, 1.3), "SOT23": (2.9, 1.3), "SOT-23-5": (2.9, 1.6), "SOT-23-6": (2.9, 1.6), "SOT-563": (1.6, 1.2),
         "SOD-123": (2.7, 1.6), "SOD-323": (1.7, 1.25), "SMA": (4.3, 2.6), "SMB": (4.3, 3.6), "SMC": (6.9, 5.9),
         "SOIC-8": (4.9, 3.9), "SOIC8": (4.9, 3.9), "MSOP-10": (3.0, 3.0), "TSSOP-20": (6.5, 4.4)}


def guess_body(package):
    """(length, width) in mm from a package/footprint name, or None."""
    p = package.upper()
    m = re.search(r"(\d+(?:\.\d+)?)X(\d+(?:\.\d+)?)MM", p)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"_(\d{4})METRIC", p)
    if m and m.group(1) in METRIC_CODE:
        return METRIC_CODE[m.group(1)]
    m = re.search(r"(?:^|[^\d])(0201|0402|0603|0805|1206|1210|1812|2010|2512)(?:[^\d]|$)", p)
    if m:
        return METRIC_CODE[IMPERIAL[m.group(1)]]
    for k, v in NAMED.items():
        if k in p.replace("_", "-"):
            return v
    return None

# ---------------- model ----------------


def read_bom_packages(path):
    """{ref: (package, value)} from a BOM CSV (a JLC pick-and-place file names no package: its BOM does)."""
    text = open(path, encoding="utf-8-sig", errors="replace").read()
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        low = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        refs = next((low[k] for k in ("designator", "designators", "reference", "references", "refs", "ref des",
                                      "refdes") if low.get(k)), "")
        pkg = next((low[k] for k in COLS["package"] if low.get(k)), "")
        val = next((low[k] for k in ("value", "val", "comment") if low.get(k)), "")
        for ref in re.split(r"[,;\s]+", refs):
            if ref:
                out[ref] = (pkg, val)
    return out


def build_model(pnp, drills=(), outline=None, copper=None, paste=None, units="mm", bom=None):
    comps = read_pnp(pnp, units)
    if bom:
        try:
            names = read_bom_packages(bom)
        except (OSError, csv.Error):
            names = {}
        for c in comps:
            pkg, val = names.get(c["ref"], ("", ""))
            c["package"], c["value"] = c["package"] or pkg, c["value"] or val
    holes_raw = [h for path in drills for h in read_excellon(path)]
    cu_flash = read_gerber(copper)[1] if copper else []
    paste_flash = read_gerber(paste)[1] if paste else []

    def Y(v):
        return -v

    parts = []
    for c in comps:
        guess = guess_body(c["package"]) or guess_body(c["value"])
        parts.append({"ref": c["ref"], "value": c["value"], "footprint": c["package"], "x": round(c["x"], 4),
                      "y": round(Y(c["y"]), 4), "rot": c["rot"], "side": c["side"], "attrs": [], "props": {},
                      "pads": [], "courtyard": [], "fab": [], "silk": [], "_guess": guess})

    def box_of(p, grow=0.0):
        g = p["_guess"]
        if not g:
            return None
        L, W = g[0] + grow, g[1] + grow
        a = math.radians(p["rot"])
        c, s = math.cos(a), math.sin(a)
        pts = []
        for dx, dy in ((-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (-L / 2, W / 2)):
            rx, ry = dx * c - dy * s, dx * s + dy * c     # CCW in y-up
            pts.append((p["x"] + rx, p["y"] - ry))       # to y-down
        return pts

    def inside(poly, x, y):
        n, ok = len(poly), False
        for i in range(n):
            x0, y0 = poly[i]
            x1, y1 = poly[(i + 1) % n]
            if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / ((y1 - y0) or 1e-12) + x0:
                ok = not ok
        return ok

    def owner(x, y, max_d=3.0):
        """The part a pad at (x, y) belongs to. A part with a known body size owns what lies inside its body (grown
        0.75 mm a side) and nothing else: without that rule a 0402 took the pads of a connector 2 mm away whose
        package name gives no size. A part with no known size owns pads by distance."""
        best = None
        for p in parts:
            if p["side"] != "top":
                continue
            b = box_of(p, 1.5)
            d = math.hypot(p["x"] - x, p["y"] - y)
            if b and inside(b, x, y):
                score = d - 100
            elif not b and d < max_d:
                score = d
            else:
                continue
            if best is None or score < best[0]:
                best = (score, p)
        return best[1] if best else None

    # paste pads become the parts' pads (no pin numbers in fab files)
    left = []
    for fx, fy, w, h in paste_flash:
        x, y = round(fx, 4), round(Y(fy), 4)
        p = owner(x, y)
        pad = {"num": "", "type": "smd", "shape": "rect", "x": x, "y": y, "w": w, "h": h, "rot": 0.0, "drill": None}
        if p:
            p["pads"].append(pad)
        else:
            left.append(pad)
    # big parts with no size in their name (modules): the leftover pads nearest them
    unsized = [p for p in parts if p["side"] == "top" and not p["_guess"]]
    for pad in left:
        near = sorted(unsized, key=lambda p: math.hypot(p["x"] - pad["x"], p["y"] - pad["y"]))
        if near and math.hypot(near[0]["x"] - pad["x"], near[0]["y"] - pad["y"]) < 12:
            near[0]["pads"].append(pad)
    # drilled holes: copper ring size from the copper layer when given
    holes = []
    extra = {"ref": "_DRILLS", "value": "", "footprint": "", "x": 0, "y": 0, "rot": 0, "side": "top",
             "attrs": ["dnp"], "props": {}, "pads": [], "courtyard": [], "fab": [], "silk": []}
    for hx, hy, d, plated in holes_raw:
        if not plated or d < 0.6:
            continue
        x, y = round(hx, 4), round(Y(hy), 4)
        outer = d + (1.6 if d >= 2.0 else 0.7)
        for cx, cy, w, h in cu_flash:
            if abs(cx - hx) < 0.05 and abs(cy - hy) < 0.05:
                outer = max(w, h)
                break
        p = owner(x, y, max_d=0.5)
        if p is None and d < 2.0:          # a header or connector: its centre is not on a pin, and its name gives no size
            near = sorted(unsized, key=lambda q: math.hypot(q["x"] - x, q["y"] - y))
            if near and math.hypot(near[0]["x"] - x, near[0]["y"] - y) < 6.0:
                p = near[0]
        pad = {"num": "", "type": "thru_hole", "shape": "circle", "x": x, "y": y, "w": outer, "h": outer,
               "rot": 0.0, "drill": d}
        if d >= 2.0 and (p is None or p["ref"][:1] == "H"):
            holes.append({"ref": p["ref"] if p else f"HOLE{len(holes) + 1}", "x": x, "y": y, "d": d, "pad_d": outer})
        elif p is not None:
            p["pads"].append(pad)
        else:
            extra["pads"].append(pad)
    for p in parts:
        b = None
        if p["pads"]:
            xs = [q["x"] for q in p["pads"]] + [q["x"] + q["w"] / 2 for q in p["pads"]] + [q["x"] - q["w"] / 2 for q in p["pads"]]
            ys = [q["y"] for q in p["pads"]] + [q["y"] + q["h"] / 2 for q in p["pads"]] + [q["y"] - q["h"] / 2 for q in p["pads"]]
            b = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
        g = box_of(p)
        if g:
            p["fab"] = [[list(q) for q in g + g[:1]]]
        if b or g:
            pts = (b or []) + (g or [])
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            m = 0.25
            p["courtyard"] = [[[min(xs) - m, min(ys) - m], [max(xs) + m, min(ys) - m], [max(xs) + m, max(ys) + m],
                               [min(xs) - m, max(ys) + m], [min(xs) - m, min(ys) - m]]]
        del p["_guess"]
    if extra["pads"]:
        parts.append(extra)
    # outline
    lines = []
    if outline:
        segs, _ = read_gerber(outline)
        lines = [[[round(a, 4), round(Y(b), 4)], [round(c, 4), round(Y(d), 4)]] for a, b, c, d in segs]
    if not lines:
        xs = [p["x"] for p in parts] + [h["x"] for h in holes]
        ys = [p["y"] for p in parts] + [h["y"] for h in holes]
        x0, y0, x1, y1 = min(xs) - 3, min(ys) - 3, max(xs) + 3, max(ys) + 3
        lines = [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]
    xs = [q[0] for pl in lines for q in pl]
    ys = [q[1] for pl in lines for q in pl]
    return {"source": pnp, "outline": lines, "bbox": [min(xs), min(ys), max(xs), max(ys)],
            "holes": holes, "parts": parts}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--pnp", required=True)
    ap.add_argument("--drill", action="append", default=[])
    ap.add_argument("--outline")
    ap.add_argument("--copper")
    ap.add_argument("--paste")
    ap.add_argument("--units", default="mm", choices=["mm", "mil", "in"])
    ap.add_argument("--bom", help="BOM CSV: package names for a pick-and-place file that has none")
    a = ap.parse_args()
    model = build_model(a.pnp, a.drill, a.outline, a.copper, a.paste, a.units, a.bom)
    json.dump(model, open(a.out, "w"), indent=0)
    print(f"{len(model['parts'])} parts, {len(model['holes'])} mounting holes, bbox {model['bbox']}")


if __name__ == "__main__":
    main()
