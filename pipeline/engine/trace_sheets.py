"""Trace sheets: the schematic with one kind of net lit at a time, the way a reviewer runs a highlighter over a print.

A wrong schematic passes every later gate, so gate P gives the owner something to trace (docs/02 section 85). For each
group of nets this writes the schematic pages with that group lit, the list of every pin the group reaches, and what a
machine can see is missing. Groups: each supply rail from its source to the pins it feeds, ground, USB, I2C, SPI, UART,
the programming header, reset and boot pins, the remaining signals page by page, and the pins left open.

    PCB_PROJECT=<board> python run.py trace_sheets            (pcb.py <board> trace)

Reads   <name>.kicad_sch and its pages, KiCad's own netlist of them (exported afresh into a temporary folder, so it
        cannot be older than the drawing), board.py RAILS / TRACE_GROUPS / TRACE_SOURCES / TRACE_NOTES and, for the
        IC comparisons, scripts/typical.py (typical_app.py).
Writes  trace/TRACE_SHEETS.html   one self-contained page: click a group or a wire, tick each item, print
        trace/TRACE_SHEETS.md     the same items as text (gate P's review sheet lists them)
        trace/trace.json          the items, nets and flags, for gates_spfr and the tests

How a wire gets its net: the drawing is read as geometry (wires, junctions, pin ends, labels, power symbols) and joined
the way Eeschema joins it; each joined group is then named from KiCad's netlist through the pins it touches. A group
whose pins sit on two nets, a pin the drawing does not hold, or a wire with no name stops the tool: a sheet that
lights the wrong wire is worse than none. Nothing here changes the schematic, the netlist or a frozen gate.

board.py (all optional)
    TRACE_GROUPS  = {"spi": ["FLASH_IO2", "FLASH_IO3"], "Current loop": ["ISENSE", "ISET"]}   add nets to a built-in
                    group (usb i2c spi uart prog reset) or make a group of your own; "-uart": ["TX_LED"] takes one out
    TRACE_SOURCES = ["VBUS"]      the rail(s) power enters on, when the tool's guess (a connector, no regulator
                    feeding it) is wrong
    TRACE_NOTES   = {"U10.5": "left open on purpose: ..."}    the designer's words beside a "look at" line that names
                    that pin or net. The line stays on the sheet: only the owner decides it is fine.
"""
import hashlib
import json
import math
import os
import re
import subprocess
import sys

import sexp
import board_cfg as BC
import netnames as NN
import toolpaths

PRJ = BC.PRJ
NAME = BC.NAME
OUT = os.path.join(PRJ, "trace")

# highlighter colours, chosen to stay apart on white paper under black ink
C_GND = "#2f9e44"
C_RAILS = ["#e03131", "#9c36b5", "#f76707", "#8d5a2b", "#f06595", "#862e2e", "#be4bdb", "#c99700", "#ff8787", "#c2255c"]
C_GROUP = {"usb": "#1c7ed6", "i2c": "#0ca678", "spi": "#7048e8", "uart": "#f59f00", "prog": "#1098ad",
           "reset": "#74b816", "open": "#868e96", "other": "#0b7285"}
TITLES = {"usb": "USB", "i2c": "I2C", "spi": "SPI", "uart": "UART", "prog": "Programming and debug header",
          "reset": "Reset and boot pins"}
ASK = {"usb": "each data and CC line from the connector to its protection and on to the chip; the pair is not swapped",
       "i2c": "every device on the bus, one pull-up a line to the right rail, SDA to SDA and SCL to SCL",
       "spi": "clock, both data lines and a chip select for every device; data out goes to data in",
       "uart": "each transmit pin goes to a receive pin, at the same voltage",
       "prog": "every header pin goes to the pin the programmer expects, and the header has a ground and a reference",
       "reset": "each pin has its pull, its capacitor or button, and nothing else holds it"}

NAME_PAT = {
    "i2c": r"(^|_)(I2C\d*|SDA\d*|SCL\d*|SMB(US|CLK|DAT)\w*)(_|$)",
    "spi": r"(^|_)(Q?SPI\d*|MOSI|MISO|SCK|SCLK|COPI|CIPO|SDI|SDO|QSPI\w*)(_|$)|(^|_)(N?CS|CSN|NSS)\d*$",
    "uart": r"(^|_)(U?S?ART\d*|TXD?\d*|RXD?\d*|RTS\d*|CTS\d*)(_|$)",
    "prog": r"(^|_)(SWDIO|SWCLK|SWD|SWO|JTAG|TCK|TMS|TDI|TDO|N?TRST|ICSP\w*|PG[CD]\d*|UPDI|DEBUG)(_|$)",
    "reset": r"(^|_)(N?RST|RSTN?|N?RESET|RESETN?|BOOT\d*|BOOTSEL|CHIP_PU|CHIP_EN|STRAP\w*)(_|$)",
    "usb": r"(^|_)USB\w*",
}
USB_PIN = r"^(D[+\-PNM]\d?|DP\d|DN\d|DM\d|CC\d?|SBU\d|ID|[TR]X\d[+\-PN]|SS[TR]X\w*)$"
GND_PAT = r"^(GND\w*|\w*_GND|[APD]GND\d*|VSS\w*|EARTH|CHASSIS|SHIELD|0V)$"
SUPPLY_PIN = r"^(V(DD|CC|BAT|IN|S|M|REF\+?|BUS|DDA|DDIO|CCA|\+)\w*|[AD]?VDD\w*|IN|VI|PVIN|AVCC|V\+|3V3|5V)$"
GROUND_PIN = r"^(GND\w*|[APD]GND\w*|VSS\w*|EP|PAD|EPAD|V-|GNDA)$"


# ------------------------------------------------------------------------------------------------------- the netlist

def _atom(node, key, default=""):
    f = sexp.first(node, key)
    return f[1] if f and len(f) > 1 and not isinstance(f[1], list) else default


def read_netlist(path):
    """KiCad's netlist: ({ref: part}, {net: {cls, pins[]}}, {(ref, pin): net})."""
    n = sexp.parse(open(path, encoding="utf-8").read())
    comps, nets, pinnet = {}, {}, {}
    for c in sexp.find(sexp.first(n, "components"), "comp"):
        props = {_atom(p, "name"): _atom(p, "value") for p in sexp.find(c, "property")}
        ls = sexp.first(c, "libsource") or []
        comps[_atom(c, "ref")] = dict(value=_atom(c, "value"), desc=_atom(c, "description"), fp=_atom(c, "footprint"),
                                      page=props.get("Sheetname", ""), part=_atom(ls, "part") if ls else "")
    for net in sexp.find(sexp.first(n, "nets"), "net"):
        name = _atom(net, "name")
        pins = []
        for nd in sexp.find(net, "node"):
            ref, pin = _atom(nd, "ref"), _atom(nd, "pin")
            fn = _atom(nd, "pinfunction")
            if fn.endswith("_" + pin):                           # KiCad's suffix for a name used twice on one part
                fn = fn[:-len(pin) - 1]
            if fn in (pin, "~"):
                fn = ""
            pins.append(dict(ref=ref, pin=pin, name=fn, type=_atom(nd, "pintype", "passive")))
            pinnet[(ref, pin)] = name
        nets[name] = dict(cls=_atom(net, "class", "Default"), pins=pins)
    return comps, nets, pinnet


# ------------------------------------------------------------------------------------------------ the drawing

def _rot(x, y, rot):
    return {0: (x, y), 90: (-y, x), 180: (-x, -y), 270: (y, -x)}[int(rot) % 360]


def _place(px, py, at, mirror):
    """A symbol-frame point (y up) on the sheet (y down) for a symbol at (x, y, rot), mirrored or not."""
    rx, ry = _rot(px, py, at[2])
    if mirror == "x":
        ry = -ry
    elif mirror == "y":
        rx = -rx
    return round(at[0] + rx, 4), round(at[1] - ry, 4)


def lib_symbol(sym):
    """{'pins': {unit: [(number, x, y, x2, y2)]}, 'box': {unit: [x0, y0, x1, y1]}} in the symbol's own frame."""
    pins, box = {}, {}
    name = sym[1]
    for sub in sexp.find(sym, "symbol"):
        m = re.match(re.escape(name.split(":")[-1]) + r"_(\d+)_(\d+)$", sub[1])
        unit = int(m.group(1)) if m else 0
        xs, ys = [], []
        for g in sub:
            if not isinstance(g, list):
                continue
            if g[0] == "pin":
                at = sexp.first(g, "at")
                x, y, a = float(at[1]), float(at[2]), math.radians(float(at[3]) if len(at) > 3 else 0)
                ln = float(_atom(g, "length", "0") or 0)
                x2, y2 = x + ln * math.cos(a), y + ln * math.sin(a)
                pins.setdefault(unit, []).append((sexp.first(g, "number")[1], x, y, round(x2, 4), round(y2, 4)))
                xs += [x, x2]; ys += [y, y2]
            else:
                for k in ("start", "end", "center", "mid"):
                    for it in sexp.find(g, k):
                        xs.append(float(it[1])); ys.append(float(it[2]))
                for pts in sexp.find(g, "pts"):
                    for it in sexp.find(pts, "xy"):
                        xs.append(float(it[1])); ys.append(float(it[2]))
                r = sexp.first(g, "radius")
                c = sexp.first(g, "center")
                if r and c:
                    xs += [float(c[1]) - float(r[1]), float(c[1]) + float(r[1])]
                    ys += [float(c[2]) - float(r[1]), float(c[2]) + float(r[1])]
        if xs:
            b = box.setdefault(unit, [min(xs), min(ys), max(xs), max(ys)])
            b[0], b[1], b[2], b[3] = min(b[0], *xs), min(b[1], *ys), max(b[2], *xs), max(b[3], *ys)
    return dict(pins=pins, box=box)


class _UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, a):
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def join(self, a, b):
        self.p[self.find(a)] = self.find(b)


def _on(seg, p, eps=0.011):
    """Point p lies on wire seg (ends included)."""
    x1, y1, x2, y2 = seg
    if min(x1, x2) - eps > p[0] or p[0] > max(x1, x2) + eps or min(y1, y2) - eps > p[1] or p[1] > max(y1, y2) + eps:
        return False
    return abs((x2 - x1) * (p[1] - y1) - (y2 - y1) * (p[0] - x1)) <= eps * max(1.0, math.hypot(x2 - x1, y2 - y1))


def read_page(path, page, nets, pinnet):
    """One schematic page as lit-able geometry.

    Returns dict(segs=[[x1, y1, x2, y2, net, group]], stubs=[[x1, y1, x2, y2, net, ref, pin, group]], dots=[[x, y, net]],
    nc=[[x, y]], parts={ref: [x0, y0, x1, y1]}, box=[x0, y0, x1, y1], problems=[text])."""
    root = sexp.parse(open(path, encoding="utf-8").read())
    libs = {s[1]: lib_symbol(s) for s in sexp.find(sexp.first(root, "lib_symbols") or [], "symbol")}
    wires = []
    for w in sexp.find(root, "wire"):
        pts = sexp.find(sexp.first(w, "pts"), "xy")
        for a, b in zip(pts, pts[1:]):
            wires.append((float(a[1]), float(a[2]), float(b[1]), float(b[2])))
    points = []                                 # (x, y, kind, payload): everything that ends at one point
    for j in sexp.find(root, "junction"):
        at = sexp.first(j, "at")
        points.append((float(at[1]), float(at[2]), "junction", None))

    def resolve(label):
        for cand in ((f"/{page}/{label}" if page else f"/{label}"), label, "/" + label):
            if cand in nets:
                return cand
        hits = [n for n in nets if NN.bare(n) == label]
        return hits[0] if len(hits) == 1 else None

    problems = []
    for kind in ("label", "global_label", "hierarchical_label"):
        for lb in sexp.find(root, kind):
            at = sexp.first(lb, "at")
            net = resolve(lb[1])
            if net is None:
                problems.append(f"page {page or 'root'}: label {lb[1]} names no net of the netlist")
            points.append((float(at[1]), float(at[2]), "label", net))
    parts, stubs, texts = {}, [], []
    for s in sexp.find(root, "symbol"):
        lib_id = _atom(s, "lib_id")
        at = sexp.first(s, "at")
        at = (float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0)
        mirror = _atom(s, "mirror")
        unit = int(_atom(s, "unit", "1") or 1)
        prop = {p[1]: p[2] for p in sexp.find(s, "property")}
        ref = prop.get("Reference", "?")
        lib = libs.get(lib_id)
        if lib is None:
            problems.append(f"page {page or 'root'}: {ref} uses {lib_id}, which the page does not embed")
            continue
        power = ref.startswith("#")
        xs, ys = [], []
        for u in (0, unit):
            for num, x, y, x2, y2 in lib["pins"].get(u, []):
                p1, p2 = _place(x, y, at, mirror), _place(x2, y2, at, mirror)
                if power:
                    net = prop.get("Value") if prop.get("Value") in nets else resolve(prop.get("Value", ""))
                    points.append((p1[0], p1[1], "power", net))
                else:
                    net = pinnet.get((ref, num))
                    if net is None:
                        problems.append(f"page {page or 'root'}: pin {ref}.{num} is drawn but not in the netlist")
                    points.append((p1[0], p1[1], "pin", net))
                    stubs.append([p1[0], p1[1], p2[0], p2[1], net, ref, num])
            b = lib["box"].get(u)
            if b:
                for cx, cy in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])):
                    q = _place(cx, cy, at, mirror)
                    xs.append(q[0]); ys.append(q[1])
        if xs and not power:
            old = parts.get(ref)
            box = [min(xs), min(ys), max(xs), max(ys)]
            parts[ref] = box if old is None else [min(old[0], box[0]), min(old[1], box[1]), max(old[2], box[2]), max(old[3], box[3])]
        elif xs:
            texts.append((min(xs) - 4, min(ys) - 4, max(xs) + 4, max(ys) + 4))
    nc = []
    for n in sexp.find(root, "no_connect"):
        at = sexp.first(n, "at")
        nc.append([float(at[1]), float(at[2])])
    for t in sexp.find(root, "text"):
        at = sexp.first(t, "at")
        size = sexp.first(sexp.first(sexp.first(t, "effects") or [], "font") or [], "size")
        h = float(size[1]) if size else 1.27
        lines = str(t[1]).split("\\n")
        texts.append((float(at[1]), float(at[2]) - h * 1.6, float(at[1]) + max(len(x) for x in lines) * h * 0.95,
                      float(at[2]) + h * 1.6 * len(lines)))

    # join: every item that ends at a point joins every wire through that point; a wire end counts as such an item
    uf = _UF(len(wires) + len(points) + 2 * len(wires))
    ends = [(w[0], w[1]) for w in wires] + [(w[2], w[3]) for w in wires]
    allpts = [(p[0], p[1], len(wires) + i) for i, p in enumerate(points)] + \
             [(e[0], e[1], len(wires) + len(points) + i) for i, e in enumerate(ends)]
    for i, e in enumerate(ends):
        uf.join(len(wires) + len(points) + i, i % len(wires))
    at_pt = {}
    for x, y, idx in allpts:
        key = (round(x * 100), round(y * 100))
        if key in at_pt:
            uf.join(idx, at_pt[key])
        else:
            at_pt[key] = idx
    for (kx, ky), idx in at_pt.items():
        p = (kx / 100.0, ky / 100.0)
        for wi, w in enumerate(wires):
            if _on(w, p):
                uf.join(idx, wi)
    named = {}                                   # cluster root: set of net names its pins, labels and power symbols give
    for i, p in enumerate(points):
        if p[2] != "junction":
            named.setdefault(uf.find(len(wires) + i), set()).add(p[3])
    net_of = {}
    for rootid, names in named.items():
        names.discard(None)
        if len(names) == 1:
            net_of[rootid] = next(iter(names))
        elif len(names) > 1:
            problems.append(f"page {page or 'root'}: one wire group touches {len(names)} nets ({', '.join(sorted(names))}): "
                            "the drawing and the netlist disagree, or this tool joins wires differently from Eeschema")
    segs = []
    for wi, w in enumerate(wires):
        net = net_of.get(uf.find(wi))
        if net is None and uf.find(wi) not in named:
            problems.append(f"page {page or 'root'}: the wire at ({w[0]}, {w[1]}) reaches no pin, label or power symbol")
        segs.append([w[0], w[1], w[2], w[3], net, uf.find(wi)])
    pin_cid = {(round(p[0] * 100), round(p[1] * 100)): uf.find(len(wires) + i) for i, p in enumerate(points) if p[2] == "pin"}
    for st in stubs:
        st.append(pin_cid[(round(st[0] * 100), round(st[1] * 100))])
    dots = [[p[0], p[1], p[3]] for p in points if p[2] in ("label", "power") and p[3]]
    xs = [v for w in wires for v in (w[0], w[2])] + [v for b in parts.values() for v in (b[0], b[2])] + \
         [v for t in texts for v in (t[0], t[2])] + [d[0] - 14 for d in dots] + [d[0] + 14 for d in dots]
    ys = [v for w in wires for v in (w[1], w[3])] + [v for b in parts.values() for v in (b[1], b[3])] + \
         [v for t in texts for v in (t[1], t[3])] + [d[1] - 3 for d in dots] + [d[1] + 3 for d in dots]
    box = [min(xs) - 8, min(ys) - 8, max(xs) + 8, max(ys) + 8] if xs else [0, 0, 297, 210]
    return dict(segs=segs, stubs=stubs, dots=dots, nc=nc, parts=parts, box=[round(v, 2) for v in box], problems=problems)


def sheet_pages(sch):
    """[(page name, file)] of a schematic: its sub-sheets, or the root alone when it has none. A root that carries
    parts beside its sub-sheets comes first, as page ''."""
    root = sexp.parse(open(sch, encoding="utf-8").read())
    out = []
    for sh in sexp.find(root, "sheet"):
        prop = {p[1]: p[2] for p in sexp.find(sh, "property")}
        out.append((prop.get("Sheetname", ""), os.path.join(os.path.dirname(sch), prop.get("Sheetfile", ""))))
    if not out or any(not _atom(s, "lib_id").startswith("power:") for s in sexp.find(root, "symbol")):
        out.insert(0, ("", sch))
    return out


# ------------------------------------------------------------------------------------------------ parts and values

def kind(ref):
    p = re.match(r"[A-Za-z]+", ref)
    p = p.group(0).upper() if p else ""
    return {"R": "R", "RN": "R", "C": "C", "L": "L", "FB": "FB", "D": "D", "LED": "D", "Q": "Q", "T": "Q", "U": "IC",
            "IC": "IC", "M": "IC", "A": "IC", "J": "J", "P": "J", "CN": "J", "CON": "J", "TP": "TP", "SW": "SW",
            "S": "SW", "F": "F", "TH": "TH", "RT": "TH", "Y": "Y", "X": "Y", "JP": "JP", "BT": "BT"}.get(p, p)


def farads(value):
    m = re.match(r"\s*(\d+)([pnuµm])(\d+)", value or "") or None
    if m:
        v = float(f"{m.group(1)}.{m.group(3)}")
    else:
        m = re.match(r"\s*(\d+(?:\.\d+)?)\s*([pnuµm])", value or "")
        if not m:
            return None
        v = float(m.group(1))
    return v * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3}[m.group(2)]


def fmt_farads(f):
    for unit, k in (("uF", 1e-6), ("nF", 1e-9), ("pF", 1e-12)):
        if f >= k * 0.9999:
            return f"{f / k:.3g} {unit}"
    return f"{f:g} F"


class Circuit:
    """The netlist with the questions the sheets ask of it."""

    def __init__(self, comps, nets):
        self.comps, self.nets = comps, nets
        self.of_ref = {}
        for n, d in nets.items():
            for p in d["pins"]:
                self.of_ref.setdefault(p["ref"], []).append((p["pin"], n, p))
        self.gnd = {n for n in nets if re.match(GND_PAT, NN.bare(n), re.I)}
        rails_cfg = {NN.bare(k.strip()) for key in (BC.get("RAILS") or {}) for k in str(key).split(",")}
        self.rails = {n for n, d in nets.items() if n not in self.gnd and not n.startswith("unconnected-") and
                      (re.search(r"power|current|switch|rail|supply", d["cls"], re.I) or NN.bare(n) in rails_cfg)}

    def two_pin(self, ref):
        return len(self.of_ref.get(ref, ())) == 2

    def far(self, ref, net):
        """The other net of a two-pin part (None for anything else)."""
        if not self.two_pin(ref):
            return None
        a, b = self.of_ref[ref]
        return b[1] if a[1] == net else a[1]

    def label(self, p, value=True):
        c = self.comps.get(p["ref"], {})
        s = f"{p['ref']}.{p['pin']}"
        if p["name"]:
            s += f" {p['name']}"
        return s + (f" ({c.get('value', '')})" if value and c.get("value") else "")

    def hang(self, ref, net):
        """A two-pin part seen from `net`: 'R7 10k to +3V3'."""
        c = self.comps.get(ref, {})
        far = self.far(ref, net)
        return f"{ref} {c.get('value', '')} to {NN.bare(far) if far else '?'}"


def rail_tree(C):
    """Rails in the order power flows: [(net, depth, came_through)] and the edges {net: [(part, other net, dir)]}.
    A part links two rails when it has pins on both: a two-pin series part (fuse, ferrite, inductor, diode, shunt),
    a transistor, or an IC. A diode and an IC with a supply-out pin give the direction; the rest follow from the
    rail power enters on."""
    edges = {n: [] for n in C.rails}
    incoming = set()
    for ref, pins in C.of_ref.items():
        on = sorted({n for _, n, _ in pins if n in C.rails})
        if len(on) < 2 or kind(ref) in ("C", "TP", "J", "SW"):
            continue
        k = kind(ref)
        if k == "R" and C.two_pin(ref):
            v = C.comps.get(ref, {}).get("value", "")
            m = re.match(r"\s*(\d+(?:\.\d+)?)\s*([kKM]?)", v)
            ohms = float(m.group(1)) * {"": 1, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)] if m else 0
            if "m" in v[:6] and not v.upper().startswith("M"):
                ohms = 0.0
            if ohms > 100:                     # a divider or pull between two rails is not a supply path
                continue
        if len(on) > 2 and k != "IC":
            continue
        for a in on:
            for b in on:
                if a == b:
                    continue
                d = 0                           # +1: a feeds b, -1: b feeds a, 0: not known from the part
                pa = [p for _, n, p in pins if n == a]
                pb = [p for _, n, p in pins if n == b]
                if k == "D":
                    if any(p["name"].upper() in ("A", "ANODE") for p in pa) and any(p["name"].upper() in ("K", "C", "CATHODE") for p in pb):
                        d = 1
                    elif any(p["name"].upper() in ("K", "C", "CATHODE") for p in pa) and any(p["name"].upper() in ("A", "ANODE") for p in pb):
                        d = -1
                elif k == "IC":
                    out_b = any(p["type"].startswith("power_out") for p in pb)
                    out_a = any(p["type"].startswith("power_out") for p in pa)
                    if out_b and not out_a:
                        d = 1
                    elif out_a and not out_b:
                        d = -1
                    else:                      # an IC that only sits on two rails (a switch pin, a sense input) is no path
                        continue
                edges[a].append((ref, b, d))
                if d == 1:
                    incoming.add(b)
    want = [n for n in C.rails if NN.bare(n) in set(BC.get("TRACE_SOURCES") or ())]
    conn = [n for n in sorted(C.rails) if n not in incoming and any(kind(p["ref"]) in ("J", "BT") for p in C.nets[n]["pins"])]
    order, seen = [], set()

    def walk(roots):
        queue = [(r, 0, None) for r in roots if r not in seen]
        seen.update(r for r, _, _ in queue)
        while queue:
            n, depth, via = queue.pop(0)
            order.append((n, depth, via))
            for ref, b, d in sorted(edges[n]):
                if b not in seen and d >= 0:
                    seen.add(b)
                    queue.append((b, depth + 1, (ref, n)))
    walk(want or conn[:1])
    while len(seen) < len(C.rails):            # a second input, or rails the walk cannot reach against a diode
        rest = [n for n in sorted(C.rails) if n not in seen]
        walk([next((n for n in rest if n in conn), rest[0])])
    return order, edges


# ------------------------------------------------------------------------------------------------------- the groups

def signal_groups(C):
    """{group id: set of nets} for the buses and ports, by name, by what a USB or debug connector's pins say, and on
    through series resistors to the net behind them (UART_TX, 1k, DBG_TX is one trace to a highlighter)."""
    sig = [n for n in C.nets if n not in C.gnd and n not in C.rails and not n.startswith("unconnected-")]
    g = {k: {n for n in sig if re.search(p, NN.bare(n).upper())} for k, p in NAME_PAT.items()}
    for ref, c in C.comps.items():
        if kind(ref) != "J":
            continue
        words = f"{c.get('value', '')} {c.get('desc', '')} {c.get('fp', '')} {c.get('part', '')}"
        for pin, n, p in C.of_ref.get(ref, ()):
            if n not in sig:
                continue
            if re.search(r"\bUSB", words, re.I) and re.match(USB_PIN, p["name"].upper()):
                g["usb"].add(n)
            if re.search(r"debug|program|\bSWD\b|JTAG|tag-?connect|\bISP\b|\bICSP\b|UPDI", words, re.I):
                g["prog"].add(n)
    for k in g:
        for _ in range(2):
            for n in sorted(g[k]):
                for p in C.nets[n]["pins"]:
                    far = C.far(p["ref"], n) if kind(p["ref"]) in ("R", "FB", "JP") else None
                    if far in sig and len(C.nets[far]["pins"]) <= 4:
                        g[k].add(far)
    extra = {}
    for key, names in (BC.get("TRACE_GROUPS") or {}).items():
        want = {n for n in C.nets if NN.bare(n) in {NN.bare(x) for x in names}}
        missing = sorted({NN.bare(x) for x in names} - {NN.bare(n) for n in want})
        if missing:
            raise SystemExit(f"board.py TRACE_GROUPS[{key!r}] names nets that are not on the board: {missing}")
        if key.startswith("-") and key[1:] in g:
            g[key[1:]] -= want
        elif key in g:
            g[key] |= want
        else:
            extra[key] = want
    return g, extra


def describe_net(C, n, skip=()):
    """One net as a line a reviewer ticks off: the pins that matter first, then what hangs on it."""
    d = C.nets[n]
    main, hang, tps = [], [], []
    for p in sorted(d["pins"], key=lambda p: ({"J": 0, "IC": 1, "Q": 2, "SW": 3}.get(kind(p["ref"]), 4), _nat(p["ref"]), _nat(p["pin"]))):
        k = kind(p["ref"])
        if k == "TP":
            tps.append(p["ref"])
        elif C.two_pin(p["ref"]) and k in ("R", "C", "L", "FB", "D", "F", "TH", "JP"):
            far = C.far(p["ref"], n)
            note = ""
            if k == "R" and (far in C.rails or far in C.gnd):
                both = {("up" if C.far(q["ref"], n) in C.rails else "down") for q in d["pins"] if kind(q["ref"]) == "R"
                        and C.two_pin(q["ref"]) and (C.far(q["ref"], n) in C.rails or C.far(q["ref"], n) in C.gnd)}
                note = " (divider)" if len(both) == 2 else " (pull-up)" if far in C.rails else " (pull-down)"
            hang.append(C.hang(p["ref"], n) + note)
        else:
            main.append(C.label(p))
    return dict(net=n, name=NN.bare(n), cls=d["cls"], main=main, hang=hang, tps=tps, pins=len(d["pins"]))


def _nat(s):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(s))]


def build_items(C, page_nets):
    """The numbered review items: [dict(id, kind, title, ask, nets, colours, rows, flags, facts)] and the general flags."""
    items = []
    order, edges = rail_tree(C)
    cfg_rails = {}
    for key, v in (BC.get("RAILS") or {}).items():
        for k in str(key).split(","):
            cfg_rails[NN.bare(k.strip())] = v
    supply_pins = []                          # every IC supply pin: (ref, pin, name, net)
    for ref, pins in sorted(C.of_ref.items(), key=lambda kv: _nat(kv[0])):
        if kind(ref) != "IC":
            continue
        for pin, n, p in sorted(pins, key=lambda x: _nat(x[0])):
            if p["type"].startswith("power_in") or re.match(SUPPLY_PIN, p["name"].upper()):
                if n not in C.gnd and not re.match(GROUND_PIN, p["name"].upper()):
                    supply_pins.append((ref, pin, p["name"], n))
    colour = {}
    for i, (n, depth, via) in enumerate(order):
        colour[n] = C_RAILS[i % len(C_RAILS)]
        d = C.nets[n]
        feeds = [C.label(p) for p in d["pins"] if kind(p["ref"]) == "IC" and (ref_pin := (p["ref"], p["pin"])) and
                 any((s[0], s[1]) == ref_pin for s in supply_pins)]
        other_ic = [C.label(p) for p in d["pins"] if kind(p["ref"]) == "IC" and C.label(p) not in feeds
                    and not (via and p["ref"] == via[0])]
        caps, cap_other, res, rest, tps, conns = [], [], [], [], [], []
        total = 0.0
        for p in sorted(d["pins"], key=lambda p: (_nat(p["ref"]), _nat(p["pin"]))):
            k, ref = kind(p["ref"]), p["ref"]
            if k == "IC":
                continue
            if any(ref == e[0] for e in edges[n]):
                continue
            far = C.far(ref, n)
            if k == "C" and far in C.gnd:
                caps.append(f"{ref} {C.comps[ref]['value']}")
                total += farads(C.comps[ref]["value"]) or 0
            elif k == "C":
                cap_other.append(C.hang(ref, n))
            elif k == "R" and far is not None:
                res.append(C.hang(ref, n))
            elif k == "TP":
                tps.append(ref)
            elif k == "J":
                conns.append(C.label(p, value=False))
            elif far is not None:
                rest.append(C.hang(ref, n))
            else:
                rest.append(C.label(p))
        down = sorted({(ref, b) for ref, b, dirn in edges[n] if dirn >= 0 and (via is None or ref != via[0])})
        facts = []
        r = cfg_rails.get(NN.bare(n))
        if isinstance(r, dict):
            facts = [f"{k.replace('_', ' ')}: {v}" for k, v in r.items()]
        elif r:
            facts = [str(r)]
        rows = []
        if via:
            c = C.comps.get(via[0], {})
            rows.append(("Comes from", [f"{NN.bare(via[1])} through {via[0]} ({c.get('value', '')})"]))
        elif conns:
            rows.append(("Comes in at", conns))
        if via and conns:
            rows.append(("Connector pins", conns))
        rows += [("Feeds these supply pins", feeds), ("Other IC pins on it", other_ic),
                 ("Goes on through", [f"{ref} ({C.comps.get(ref, {}).get('value', '')}) to {NN.bare(b)}" for ref, b in down]),
                 (f"Capacitors to ground ({len(caps)}, {fmt_farads(total)} in all)" if caps else "Capacitors to ground", caps),
                 ("Capacitors to another net", cap_other), ("Resistors", res), ("Other parts", rest), ("Test points", tps)]
        flags = []
        if feeds and not caps:
            flags.append(f"{NN.bare(n)} feeds {len(feeds)} supply pin(s) and has no capacitor to ground")
        if not via and not conns and not any(p["type"].startswith("power_out") for p in d["pins"]):
            flags.append(f"{NN.bare(n)}: no source found (no connector, no regulator output, no series part from another rail)")
        items.append(dict(kind="rail", key=f"rail:{n}", title=f"Rail {NN.bare(n)}", depth=depth,
                          ask="from its source to every pin it feeds: each supply pin listed is on the right rail, with its capacitor",
                          nets=[n], colours={n: colour[n]}, rows=[(a, b) for a, b in rows if b], flags=flags, facts=facts))
    gen_flags = []
    for ref, pin, name, n in supply_pins:
        if n not in C.rails:
            gen_flags.append(f"supply pin {ref}.{pin} {name} is on {NN.bare(n)}, which is not a supply rail"
                             + (" (it is not connected)" if n.startswith("unconnected-") else ""))
    # ground
    if C.gnd:
        rows, flags = [], []
        for n in sorted(C.gnd):
            d = C.nets[n]
            ic = [C.label(p) for p in sorted(d["pins"], key=lambda p: (_nat(p["ref"]), _nat(p["pin"]))) if kind(p["ref"]) == "IC"]
            j = [C.label(p, value=False) for p in d["pins"] if kind(p["ref"]) == "J"]
            by = {}
            for p in d["pins"]:
                if kind(p["ref"]) not in ("IC", "J"):
                    by.setdefault(kind(p["ref"]), []).append(p["ref"])
            words = {"C": "capacitors", "R": "resistors", "D": "diodes", "Q": "transistors", "TP": "test points", "SW": "switches",
                     "H": "mounting holes", "L": "inductors", "FB": "ferrites", "F": "fuses", "TH": "thermistors", "Y": "crystals"}
            rows += [(f"{NN.bare(n)}: IC ground pins", ic), (f"{NN.bare(n)}: connector pins", j),
                     (f"{NN.bare(n)}: other parts", [f"{len(v)} {words.get(k, k)} ({', '.join(sorted(set(v), key=_nat))})"
                                                      for k, v in sorted(by.items())])]
        for ref, pins in C.of_ref.items():
            for pin, n, p in pins:
                if kind(ref) in ("IC", "J") and re.match(GROUND_PIN, p["name"].upper()) and n not in C.gnd:
                    flags.append(f"{ref}.{pin} is named {p['name']} but is on {NN.bare(n)}, not ground")
        items.append(dict(kind="gnd", key="gnd", title="Ground", ask="every ground pin of every IC and connector is on it, and nothing that should float is",
                          nets=sorted(C.gnd), colours={n: C_GND for n in C.gnd}, rows=[(a, b) for a, b in rows if b], flags=flags, facts=[]))
    # buses and ports
    g, extra = signal_groups(C)
    grouped = set()
    empty = []
    for key in ("usb", "i2c", "spi", "uart", "prog", "reset"):
        if not g[key]:
            empty.append(TITLES[key])
            continue
        grouped |= g[key]
        flags = []
        if key == "i2c":
            for n in sorted(g[key]):
                ups = [p["ref"] for p in C.nets[n]["pins"] if kind(p["ref"]) == "R" and C.far(p["ref"], n) in C.rails]
                if re.search(r"SDA|SCL", NN.bare(n).upper()) and len(ups) != 1:
                    flags.append(f"{NN.bare(n)} has {len(ups)} pull-up resistors" + (f" ({', '.join(ups)})" if ups else ""))
        if key == "uart":
            for n in sorted(g[key]):
                names = [p["name"].upper() for p in C.nets[n]["pins"] if kind(p["ref"]) in ("IC", "J") and p["name"]]
                tx, rx = [x for x in names if "TX" in x], [x for x in names if "RX" in x]
                if (len(tx) > 1 and not rx) or (len(rx) > 1 and not tx):
                    flags.append(f"{NN.bare(n)} joins {len(tx) or len(rx)} pins all named {'TX' if tx else 'RX'}: check it is crossed over")
        items.append(dict(kind="bus", key=key, title=TITLES[key], ask=ASK[key], nets=sorted(g[key]),
                          colours={n: C_GROUP[key] for n in g[key]}, lines=[describe_net(C, n) for n in sorted(g[key], key=_nat)],
                          rows=[], flags=flags, facts=[]))
    for i, (title, want) in enumerate(sorted(extra.items())):
        grouped |= want
        items.append(dict(kind="bus", key=f"own:{title}", title=title, ask="every pin listed is meant to be on it, and none is missing",
                          nets=sorted(want), colours={n: C_RAILS[(i + 3) % len(C_RAILS)] for n in want},
                          lines=[describe_net(C, n) for n in sorted(want, key=_nat)], rows=[], flags=[], facts=[]))
    if empty:
        items.append(dict(kind="none", key="none", title="Not on this board: " + ", ".join(empty),
                          ask="the board is meant to have none of these (a bus under another name would be listed with the signals of its page)",
                          nets=[], colours={}, rows=[], flags=[], facts=[]))
    # the remaining signals, page by page
    home, order = {}, [x for x, _ in page_nets]
    for n, d in C.nets.items():
        count = {}
        for p in d["pins"]:
            pg = C.comps.get(p["ref"], {}).get("page", "")
            pg = pg if pg in order else ""          # a one-page schematic: KiCad names the root after the project
            count[pg] = count.get(pg, 0) + 1
        home[n] = max(count, key=lambda pg: (count[pg], -order.index(pg) if pg in order else 0)) if count else ""
        if not any(n in here and pg == home[n] for pg, here in page_nets):        # drawn only on another page
            home[n] = next((pg for pg, here in page_nets if n in here), home[n])
    for page, here in page_nets:
        rest = sorted((n for n in here if home[n] == page and n not in grouped and n not in C.rails and n not in C.gnd
                       and not n.startswith("unconnected-")), key=_nat)
        if rest:
            items.append(dict(kind="page", key=f"page:{page}", page=page, title=f"Other signals on page {page or 'root'}",
                              ask="each net goes from the pin that drives it to the pins that use it, and to nothing else",
                              nets=rest, colours={n: C_GROUP["other"] for n in rest},
                              lines=[describe_net(C, n) for n in rest], rows=[], flags=[], facts=[]))
    # pins left open
    opens = {}
    for n, d in C.nets.items():
        if n.startswith("unconnected-") or len(d["pins"]) == 1:
            for p in d["pins"]:
                opens.setdefault(p["ref"], []).append((p, n))
    if opens:
        rows = []
        for ref in sorted(opens, key=_nat):
            c = C.comps.get(ref, {})
            rows.append((f"{ref} ({c.get('value', '')})", [f"{p['pin']} {p['name']}".strip() for p, _ in sorted(opens[ref], key=lambda x: _nat(x[0]['pin']))]))
        for ref, lst in opens.items():
            for p, n in lst:
                if not n.startswith("unconnected-") and "no_connect" not in p["type"]:
                    gen_flags.append(f"net {NN.bare(n)} has one pin only ({ref}.{p['pin']}): a name typed two ways, or a missing wire")
        items.append(dict(kind="open", key="open", title="Pins left open", ask="each open pin may be left open (the datasheet says so), and none is an input that floats",
                          nets=sorted({n for lst in opens.values() for _, n in lst}), colours={}, rows=rows, flags=[], facts=[]))
    return items, gen_flags


# ---------------------------------------------------------------------------------------------------------- output

def export_svgs(sch, tmp):
    """KiCad's own drawing of every page, black ink on no background, without the drawing sheet: {page name: svg}."""
    r = subprocess.run([toolpaths.kicad_cli(), "sch", "export", "svg", "-b", "-e", "-n", "-o", tmp, sch],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"kicad-cli sch export svg failed: {(r.stdout + r.stderr)[-400:]}")
    base = os.path.splitext(os.path.basename(sch))[0]
    out = {}
    for f in os.listdir(tmp):
        if f.endswith(".svg"):
            stem = f[:-4]
            out["" if stem == base else stem[len(base) + 1:]] = open(os.path.join(tmp, f), encoding="utf-8").read()
    return out


def export_netlist(sch, tmp):
    out = os.path.join(tmp, "trace.net")
    r = subprocess.run([toolpaths.kicad_cli(), "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, sch],
                       capture_output=True, text=True)
    if r.returncode or not os.path.exists(out):
        raise SystemExit(f"kicad-cli sch export netlist failed: {(r.stdout + r.stderr)[-400:]}")
    return out


def nets_sha(nets):
    """One hash of which pin is on which net: gates_spfr compares it with the frozen parts, so a sheet lists the trace
    items only while they describe the schematic that is being approved. nets: {name: ["U3.2", ...]}."""
    canon = sorted((n, sorted(p)) for n, p in nets.items())
    return hashlib.sha256(json.dumps(canon, separators=(",", ":")).encode("utf-8")).hexdigest()


def _noted(flags):
    notes = BC.get("TRACE_NOTES") or {}
    out = []
    for f in flags:
        hit = next((k for k in notes if re.search(r"(?<![\w.])" + re.escape(k) + r"(?![\w])", f)), None)
        out.append(f + (f". Designer's note: {notes[hit]}" if hit else ""))
    return out


def markdown(doc):
    L = [f"# {doc['title']}: trace sheets", "",
         f"Board {doc['board']} rev {doc['rev']}, {len(doc['nets'])} nets on {len(doc['pages'])} schematic page(s). "
         "Open TRACE_SHEETS.html, click an item and follow the lit wires with this list beside them.", ""]
    for it in doc["items"]:
        L.append(f"## {it['id']} {it['title']}")
        L.append(f"Check: {it['ask']}." + (f" Pages: {', '.join(x or 'root' for x in it['pages'])}." if it.get("pages") else ""))
        for f in it.get("facts", []):
            L.append(f"- {f}")
        for a, b in it.get("rows", []):
            L.append(f"- {a}: {', '.join(b)}")
        for ln in it.get("lines", []):
            L.append(f"- {ln['name']}: {', '.join(ln['main'])}" + (f"; {', '.join(ln['hang'])}" if ln["hang"] else "")
                     + (f"; test point {', '.join(ln['tps'])}" if ln["tps"] else ""))
        for f in it["flags"]:
            L.append(f"- LOOK AT: {f}")
        L.append("")
    if doc["flags"]:
        L += ["## Look at", ""] + [f"- {f}" for f in doc["flags"]] + [""]
    return "\n".join(L)


def build(prj=None, name=None):
    import tempfile
    sch = os.path.join(prj or PRJ, f"{name or NAME}.kicad_sch")
    if not os.path.exists(sch):
        raise SystemExit(f"{os.path.basename(sch)} is missing: draw the schematic first (pcb.py <board> gate-p, or gate-a)")
    with tempfile.TemporaryDirectory() as tmp:
        comps, nets, pinnet = read_netlist(export_netlist(sch, tmp))
    C = Circuit(comps, nets)
    pages, problems, drawn = [], [], set()
    for page, path in sheet_pages(sch):
        g = read_page(path, page, nets, pinnet)
        problems += g.pop("problems")
        drawn |= {(s[5], s[6]) for s in g["stubs"]}
        g["name"] = page
        pages.append(g)
    missing = sorted(set(pinnet) - drawn)
    if missing:
        problems.append(f"{len(missing)} netlist pin(s) are on no page: " + ", ".join(f"{r}.{p}" for r, p in missing[:12]))
    if problems:
        for p in problems[:30]:
            print("FAIL", p)
        raise SystemExit(f"trace sheets: {len(problems)} problem(s) matching the drawing to the netlist; no sheet written")
    page_nets = [(g["name"], {s[4] for s in g["segs"]} | {s[4] for s in g["stubs"]}) for g in pages]
    items, gen_flags = build_items(C, page_nets)
    gen_flags = _noted(gen_flags)
    for i, it in enumerate(items, 1):
        it["id"] = f"T{i}"
        it["flags"] = _noted(it["flags"])
        it["pages"] = [pg for pg, here in page_nets if here & set(it["nets"])]
    covered = {n for it in items for n in it["nets"]}
    left = sorted(set(nets) - covered)
    if left:
        raise SystemExit(f"trace sheets: {len(left)} net(s) are in no item: {left[:10]}")
    design = {}
    try:
        import design as D
        design = dict(getattr(D, "BOARD", {}))
        titles = dict(getattr(D, "GROUP_TITLES", {}))
    except Exception:
        titles = {}
    doc = dict(board=NAME, rev=BC.get("REV", "A"), title=design.get("title", NAME), items=items, flags=gen_flags,
               nets_sha=nets_sha({n: [f"{p['ref']}.{p['pin']}" for p in d["pins"]] for n, d in nets.items()}),
               nets={n: dict(cls=d["cls"], pins=[[p["ref"], p["pin"], p["name"]] for p in d["pins"]]) for n, d in nets.items()},
               pages=[g["name"] for g in pages], page_titles={g["name"]: titles.get(re.sub(r"_\d+$", "", g["name"]), "") for g in pages})
    return doc, pages, C


def main():
    import tempfile
    import trace_page
    import typical_app
    doc, pages, C = build()
    doc["ics"] = typical_app.build(C, pages)
    for ic in doc["ics"]["ics"]:
        ic["flags"] = _noted(ic["flags"])
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        svgs = export_svgs(os.path.join(PRJ, f"{NAME}.kicad_sch"), tmp)
    page_html = trace_page.render(doc, pages, svgs)
    with open(os.path.join(OUT, "TRACE_SHEETS.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page_html)
    with open(os.path.join(OUT, "TRACE_SHEETS.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(markdown(doc) + typical_app.markdown(doc["ics"]))
    with open(os.path.join(OUT, "trace.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
        f.write("\n")
    flags = len(doc["flags"]) + sum(len(it["flags"]) for it in doc["items"])
    ic_flags = sum(len(ic["flags"]) for ic in doc["ics"]["ics"])
    print(f"trace sheets: {len(doc['items'])} items (T1 to T{len(doc['items'])}), {len(doc['nets'])} nets, "
          f"{len(pages)} page(s), {flags} to look at")
    print(f"IC comparisons: {len(doc['ics']['ics'])} major IC(s), {ic_flags} to look at"
          + (f"; NOT COMPARED: {', '.join(doc['ics']['todo'])}" if doc["ics"]["todo"] else ""))
    print(f"wrote trace/TRACE_SHEETS.html ({len(page_html) // 1024} KB), TRACE_SHEETS.md and trace.json in {os.path.basename(PRJ)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
