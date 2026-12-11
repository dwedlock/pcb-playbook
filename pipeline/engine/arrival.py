#!/usr/bin/env python3
"""arrival.py: check a board that has just come back from the fab, before anything is fitted or powered.

From the board's routed .kicad_pcb and a short `inspect.json` in the board folder it writes the arrival pack
(docs/10-arrival-inspection.md is the procedure it fills in):

  arrival/ARRIVAL_<board>.md   every check numbered, each with its pass range, in the order the owner does them
  arrival/arrival.json         the same checks, machine-readable (`score` reads it)
  arrival/map_probe_top.png    probe points P1.. and GND points G1.. on a drawing of the board (and _bottom when used)
  arrival/map_visual_top.png   pin 1 / cathode of every polarised part, bridge-risk spots B1.., photo windows W1..
  arrival/windows/W<n>.png     what each close-up photo window should look like (refs, pin 1 dots, bridge spots)
  arrival/scores/<date>_<readings>.md   `score`'s table with the readings as reported: the board's hardware test record
                               (HW_TESTS.json, engine/hw_tests.py) points at it

Expected resistances come from the board's own resistor network: every resistor, inductor, ferrite, fuse and
low-value shunt that is fitted on arrival, with ICs, diodes and capacitors open. That value is the most a healthy
board can read (anything else on the rail only lowers it), so a reading above it means a resistor is missing or open,
and a reading near zero is a short.

Usage (KiCad's Python for the pack, any Python 3 for scoring):
  $KICAD_PY arrival.py <board dir> [--pcb file] [--config inspect.json] [--out dir] [--no-render]
  python3   arrival.py <board dir> score <readings.txt> [--out dir]

readings.txt: one reading per line, `<check> <value>`, for example `P3 51.2k`, `P3 OL`, `D2 0.52`, `V4 5.13`,
`I1 18mA`; a line `board 2` starts the next board, so both assembled boards go in one file and are compared.
"""
import argparse
import datetime
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

import netnames as NN

POWER_CLASSES = ("Power", "HighCurrent", "Supply", "Rail", "Power_Rail")
POWER_NAME = re.compile(r"^(\+|-)|^(V(CC|DD|IN|SYS|BAT|BUS|IO|OUT|CORE|REF)\w*)$|(^|_)\d+V\d*(_|$)|^\d+V\d*|^(SYS|BAT|VBAT|VSYS|VBUS|AVDD|DVDD)\b",
                        re.I)
SHORT_OHM = 5.0          # a reading under this is a short: stop, no power
LOW_OHM = 1000.0         # under this (and well under the resistor-only value) needs the second board to compare
MEASURED_TOL = 0.3      # a reading this far outside the range good boards gave is a CHECK
WINDOW_MM = (24.0, 18.0)  # a close-up photo window: a phone macro shot or a USB microscope at its lowest zoom


# ----------------------------------------------------------------------------------------------- values and units
def parse_value(text, unit="ohm"):
    """'51.2k' -> 51200.0, '10m' (ohm) -> 0.01, 'OL' -> inf, '4k7' -> 4700, '18mA' -> 0.018 (A), '5.13' -> 5.13."""
    if text is None:
        return None
    t = str(text).strip().replace("Ω", "").replace("ohms", "").replace("ohm", "").replace("Ohm", "").replace("µ", "u")
    if re.fullmatch(r"(?i)(ol|open|inf|o\.l\.|>.*|∞|1\.?)", t) and t not in ("1",):
        if t.lower() in ("ol", "open", "inf", "o.l.", "∞") or t.startswith(">"):
            return math.inf
    t = re.sub(r"(?i)(v|a|r)$", lambda m: "" if m.group(1).lower() in "va" else "", t) if unit != "ohm" else t
    m = re.fullmatch(r"(?i)\s*([0-9]*\.?[0-9]+)\s*([pnumkKMGR]?)([0-9]*)\s*(?:[VvAa])?\s*", t)
    if not m:
        return None
    num, pre, tail = m.group(1), m.group(2), m.group(3)
    if tail:                                   # 4k7 style
        num = num + "." + tail
    mult = {"": 1, "R": 1, "r": 1, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}
    return float(num) * mult[pre]


def resistor_ohms(value):
    """A resistor's value field to ohms: '10k 1%', '41.2k', '0R', '10mR', '0.01', '10 mOhm', '100'. None if unreadable."""
    if not value:
        return None
    v = value.replace("Ω", "").replace("ohm", "").replace("Ohm", "").replace("OHM", "").strip()
    m = re.match(r"(?i)\s*([0-9]*\.?[0-9]+)\s*(m|k|K|M|R|r)?([0-9]*)", v)
    if not m:
        return None
    num, pre, tail = m.group(1), m.group(2) or "", m.group(3)
    if tail and pre:
        num = num + "." + tail
    return float(num) * {"": 1, "R": 1, "r": 1, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6}[pre]


def fmt_ohm(r):
    if r is None:
        return "?"
    if math.isinf(r):
        return "open"
    if r >= 1e6:
        return f"{r / 1e6:.3g} M"
    if r >= 1e3:
        return f"{r / 1e3:.3g} k"
    return f"{r:.3g}"


def fmt_v(v):
    return f"{v:.3g} V" if v is not None else "?"


# ----------------------------------------------------------------------------------------------- board model (pcbnew)
def load_board(pcb_path):
    """Everything the pack needs from the .kicad_pcb, in mm, origin at the board outline's top-left corner (y down)."""
    import pcbnew
    mm = pcbnew.ToMM
    b = pcbnew.LoadBoard(pcb_path)
    ps = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(ps, True)
    outline = []
    for i in range(ps.OutlineCount()):
        o = ps.Outline(i)
        outline.append([(mm(o.CPoint(j).x), mm(o.CPoint(j).y)) for j in range(o.PointCount())])
    xs = [p[0] for ring in outline for p in ring]
    ys = [p[1] for ring in outline for p in ring]
    x0, y0 = min(xs), min(ys)
    W, H = max(xs) - x0, max(ys) - y0
    outline = [[(x - x0, y - y0) for x, y in ring] for ring in outline]
    netclass = {}
    for name, net in b.GetNetsByName().items():
        try:
            netclass[str(name)] = net.GetNetClassName()
        except Exception:
            netclass[str(name)] = "Default"

    def poly(p, layer):
        sps = p.GetEffectivePolygon(layer, pcbnew.ERROR_INSIDE)
        if sps.OutlineCount() == 0:
            return []
        o = sps.Outline(0)
        return [(mm(o.CPoint(j).x) - x0, mm(o.CPoint(j).y) - y0) for j in range(o.PointCount())]

    parts = {}
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        fields = {f.GetName(): f.GetText() for f in fp.GetFields()}
        side = "bottom" if fp.IsFlipped() else "top"
        pads = []
        for p in fp.Pads():
            tht = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH,)
            npth = p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
            on_f, on_b = p.IsOnLayer(pcbnew.F_Cu), p.IsOnLayer(pcbnew.B_Cu)
            if npth or not (on_f or on_b):
                continue
            layer = pcbnew.F_Cu if on_f else pcbnew.B_Cu
            pads.append(dict(num=p.GetNumber(), net=p.GetNetname(), x=mm(p.GetPosition().x) - x0,
                             y=mm(p.GetPosition().y) - y0, w=mm(p.GetSizeX()), h=mm(p.GetSizeY()),
                             tht=tht, drill=mm(p.GetDrillSizeX()) if tht else 0.0, top=on_f, bottom=on_b,
                             poly=poly(p, layer), poly_b=poly(p, pcbnew.B_Cu) if (tht and on_b) else None))
        parts[ref] = dict(ref=ref, value=fp.GetValue(), fpid=fp.GetFPIDAsString().split(":")[-1], side=side,
                          x=mm(fp.GetPosition().x) - x0, y=mm(fp.GetPosition().y) - y0,
                          rot=fp.GetOrientationDegrees(), dnp=bool(fp.IsDNP()), nobom=bool(fp.IsExcludedFromBOM()),
                          tht=bool(fp.GetAttributes() & pcbnew.FP_THROUGH_HOLE), desc=fields.get("Description", ""),
                          lcsc=fields.get("LCSC", "") or fields.get("LCSC Part #", "") or fields.get("JLC", ""), pads=pads)
    return dict(file=os.path.abspath(pcb_path), W=W, H=H, origin=(x0, y0), outline=outline, netclass=netclass,
                parts=parts)


# ----------------------------------------------------------------------------------------------- nets and rails
def is_power(net, netclass, cfg):
    if not net or net.startswith("unconnected") or net in cfg["gnd"]:
        return False
    if net in cfg.get("not_power", []):
        return False
    if net in cfg["_rail_names"]:
        return True
    if netclass.get(net, "Default") in POWER_CLASSES:
        return True
    if cfg.get("_classes_used"):              # the board sorts its supplies into net classes: trust them
        return False
    return bool(POWER_NAME.search(NN.bare(net)))


def net_kind(net, model, cfg):
    """gnd, power or signal. A net joined to a supply by an inductor, ferrite or shunt (a switch node, a filtered rail)
    counts as that supply: a bridge on it reaches the supply."""
    if not net or net.startswith("unconnected"):
        return "nc"
    if net in cfg["gnd"]:
        return "gnd"
    if is_power(net, model["netclass"], cfg):
        return "power"
    U = cfg.get("_dc_union")
    if U is not None and U.find(net) in cfg.get("_power_roots", set()):
        return "power"
    return "signal"


def fitted(part, cfg, stage="arrival"):
    """Fitted on arrival: in the fab's assembly BOM when inspect.json names it ('fab_bom'), else not DNP; never a part
    on the owner's fit list ('not_fitted') or a pad-only footprint (excluded from the BOM: test pads, holes, logos).
    stage 'power': also the parts the owner fits before first power ('fit_before_power')."""
    ref = part["ref"]
    if stage == "power" and ref in cfg.get("fit_before_power", {}) and not part["dnp"]:
        return True
    if ref in cfg["not_fitted"] or ref in cfg.get("fit_before_power", {}) or part["dnp"] or part["nobom"]:
        return False
    if cfg.get("_fab_refs") is not None:
        return ref in cfg["_fab_refs"]
    return True


def read_fab_bom(path):
    """Designators in a fab assembly BOM CSV (JLC: 'Designator'; KiCad: 'Reference' / 'Designators')."""
    import csv
    refs = set()
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            # a line with a part-number column and nothing in it is not fitted by the fab (JLC leaves it unselected:
            # demo5v's J3, listed with no LCSC code), so its designators do not count as fitted on arrival
            codes = [v for k, v in row.items() if k and re.search(r"lcsc|jlc|part ?#|part number|mpn", k, re.I)]
            if codes and not any((c or "").strip() for c in codes):
                continue
            for k, v in row.items():
                if k and k.strip().lower() in ("designator", "designators", "reference", "references", "refs"):
                    refs |= {x.strip() for x in re.split(r"[,\s]+", v or "") if x.strip()}
    return refs


class Union:
    def __init__(self):
        self.p = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def join(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def dc_network(model, cfg, state="arrival"):
    """The board's DC resistor network: (union of nets joined by near-zero parts, [(netA, netB, ohms, ref)], notes).
    state 'arrival' leaves out the owner's fit list; 'full' fits everything but DNP."""
    U = Union()
    edges, notes, joins = [], [], {}
    opens = set(cfg.get("open", []))
    for ref, p in model["parts"].items():
        if p["dnp"] or ref in opens:
            continue
        if state == "arrival" and not fitted(p, cfg, "power"):
            continue
        nets = {}
        for pad in p["pads"]:
            if pad["net"] and not pad["net"].startswith("unconnected"):
                nets.setdefault(pad["num"], pad["net"])
        distinct = sorted(set(nets.values()))
        pre = re.match(r"[A-Za-z]+", ref)
        pre = pre.group(0).upper() if pre else ""
        if pre in ("L", "FB", "F", "FUSE", "SH", "NT") or (pre == "JP" and "bridged" in p["fpid"].lower()):
            nums = sorted(set(nets))
            if len(nums) == 2 or (len(distinct) == 2 and pre in ("F", "FB", "SH", "NT")):
                for n in distinct[1:]:
                    U.join(distinct[0], n)
                joins.setdefault(ref, distinct)
            elif len(distinct) > 2:
                notes.append(f"{ref} ({p['value']}) has {len(nums)} pads on {len(distinct)} nets: treated as open; add "
                             f"its windings to inspect.json 'links' if they matter")
        elif pre in ("R", "RS", "RN", "RT", "TH", "NTC"):
            ohms = resistor_ohms(p["value"])
            if ohms is None:
                if len(distinct) >= 2:
                    notes.append(f"{ref} value '{p['value']}' not read as ohms: left open")
                continue
            if len(distinct) < 2:
                continue
            if ohms < 1.0:                      # shunts and 0R links: one node
                for n in distinct[1:]:
                    U.join(distinct[0], n)
                joins.setdefault(ref, distinct)
            elif len(nets) == 2:
                a, bnet = [nets[k] for k in sorted(nets)]
                if a != bnet:
                    edges.append((a, bnet, ohms, ref))
            elif pre == "RN" and len(nets) in (4, 8):
                nums = sorted(nets, key=lambda s: int(re.sub(r"\D", "", s) or 0))
                n = len(nums)
                for i in range(n // 2):
                    a, bnet = nets[nums[i]], nets[nums[n - 1 - i]]
                    if a != bnet:
                        edges.append((a, bnet, ohms, ref))
                notes.append(f"{ref}: resistor array read as isolated pins 1-{n}, 2-{n - 1}, ...")
            else:
                notes.append(f"{ref} ({p['value']}) has {len(nets)} pads: left open")
    for link in cfg.get("links", []):
        ref, a, bpad = link[0], str(link[1]), str(link[2])
        p = model["parts"].get(ref)
        if not p or (state == "arrival" and not fitted(p, cfg, "power")):
            continue
        na = next((q["net"] for q in p["pads"] if q["num"] == a), None)
        nb = next((q["net"] for q in p["pads"] if q["num"] == bpad), None)
        if na and nb:
            U.join(na, nb)
            joins.setdefault(ref, [na, nb])
    return U, edges, notes, joins


def effective_resistance(U, edges, a, b):
    """DC resistance between nets a and b through the resistor network (Laplacian solve). inf if no path."""
    import numpy as np
    ra, rb = U.find(a), U.find(b)
    if ra == rb:
        return 0.0
    adj = {}
    for x, y, ohm, _ in edges:
        x, y = U.find(x), U.find(y)
        if x == y:
            continue
        adj.setdefault(x, []).append((y, ohm))
        adj.setdefault(y, []).append((x, ohm))
    seen, stack = {ra}, [ra]
    while stack:
        n = stack.pop()
        for m, _ in adj.get(n, []):
            if m not in seen:
                seen.add(m)
                stack.append(m)
    if rb not in seen:
        return math.inf
    nodes = sorted(seen)
    idx = {n: i for i, n in enumerate(nodes)}
    L = np.zeros((len(nodes), len(nodes)))
    for x, y, ohm, _ in edges:
        x, y = U.find(x), U.find(y)
        if x == y or x not in idx or y not in idx:
            continue
        g = 1.0 / ohm
        i, j = idx[x], idx[y]
        L[i, i] += g
        L[j, j] += g
        L[i, j] -= g
        L[j, i] -= g
    keep = [i for i in range(len(nodes)) if i != idx[rb]]
    Lr = L[np.ix_(keep, keep)]
    e = np.zeros(len(keep))
    e[keep.index(idx[ra])] = 1.0
    v = np.linalg.lstsq(Lr, e, rcond=None)[0]
    return float(v[keep.index(idx[ra])])


def resistor_path(U, edges, a, b, limit=4):
    """The resistors that set the reading: those directly on net a (for the 'what it is' column)."""
    ra = U.find(a)
    out = []
    for x, y, ohm, ref in edges:
        if U.find(x) == ra or U.find(y) == ra:
            other = y if U.find(x) == ra else x
            out.append(f"{ref} {fmt_ohm(ohm)} to {NN.bare(other)}")
    return out[:limit] + ([f"+{len(out) - limit} more"] if len(out) > limit else [])


# ----------------------------------------------------------------------------------------------- geometry
def _seg_dist(P, A, B):
    """Distance from points P (n,2) to segments A->B (m,2): (n,m)."""
    import numpy as np
    AB = B - A
    AP = P[:, None, :] - A[None, :, :]
    t = np.clip((AP * AB[None]).sum(-1) / np.maximum((AB * AB).sum(-1)[None], 1e-12), 0, 1)
    C = A[None] + t[..., None] * AB[None]
    return np.sqrt(((P[:, None, :] - C) ** 2).sum(-1))


def poly_gap(pa, pb):
    """Copper gap between two pad polygons (0 if they touch)."""
    import numpy as np
    if not pa or not pb:
        return math.inf
    A = np.array(pa)
    B = np.array(pb)
    a2, b2 = np.roll(A, -1, 0), np.roll(B, -1, 0)
    return float(min(_seg_dist(A, B, b2).min(), _seg_dist(B, A, a2).min()))


def pad_box(pad):
    xs = [p[0] for p in pad["poly"]] or [pad["x"]]
    ys = [p[1] for p in pad["poly"]] or [pad["y"]]
    return min(xs), min(ys), max(xs), max(ys)


def part_box(part, side=None):
    boxes = [pad_box(p) for p in part["pads"] if p["poly"]]
    if not boxes:
        return part["x"] - 0.5, part["y"] - 0.5, part["x"] + 0.5, part["y"] + 0.5
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def pitch(part):
    """Smallest centre distance between two pads of the part (its pin pitch)."""
    pads = [p for p in part["pads"] if p["poly"]]
    best = math.inf
    for i in range(len(pads)):
        for j in range(i + 1, len(pads)):
            d = math.hypot(pads[i]["x"] - pads[j]["x"], pads[i]["y"] - pads[j]["y"])
            if d > 0.05:
                best = min(best, d)
    return best


def compass(dx, dy):
    """Direction of (dx, dy) from a part's centre in the top view (y down), as words."""
    if math.hypot(dx, dy) < 0.05:
        return "centre"
    ang = math.degrees(math.atan2(-dy, dx)) % 360
    names = ["right", "top-right", "top", "top-left", "left", "bottom-left", "bottom", "bottom-right"]
    return names[int(((ang + 22.5) % 360) // 45)]


# ----------------------------------------------------------------------------------------------- checks
def bridge_risks(model, cfg, gap_power_gnd=0.5, gap_other=0.3):
    """Pad pairs on different nets close enough for a solder bridge, ranked by what a bridge would do."""
    sev = {("gnd", "power"): 3, ("power", "power"): 3, ("power", "signal"): 2, ("gnd", "signal"): 1,
           ("signal", "signal"): 1}
    why = {3: "short across a supply", 2: "supply onto a pin", 1: "signal bridge"}
    pads = []
    for ref, p in model["parts"].items():        # every pad: a stencil pastes the pads of unfitted parts too
        for pad in p["pads"]:
            if pad["poly"] and pad["net"] and not pad["net"].startswith("unconnected"):
                pads.append((ref, pad, pad_box(pad), "top" if pad["top"] else "bottom"))
    cell = 1.0
    grid = {}
    for i, (_, _, bx, _) in enumerate(pads):
        for gx in range(int(bx[0] // cell) - 1, int(bx[2] // cell) + 2):
            for gy in range(int(bx[1] // cell) - 1, int(bx[3] // cell) + 2):
                grid.setdefault((gx, gy), []).append(i)
    seen, out = set(), []
    for cellv in grid.values():
        for ii in range(len(cellv)):
            for jj in range(ii + 1, len(cellv)):
                i, j = cellv[ii], cellv[jj]
                if (i, j) in seen:
                    continue
                seen.add((i, j))
                ra, pa, ba, sa = pads[i]
                rb, pb, bb, sb = pads[j]
                if pa["net"] == pb["net"]:
                    continue
                if not (pa["tht"] or pb["tht"]) and sa != sb:
                    continue
                if ba[0] - bb[2] > gap_power_gnd or bb[0] - ba[2] > gap_power_gnd or \
                        ba[1] - bb[3] > gap_power_gnd or bb[1] - ba[3] > gap_power_gnd:
                    continue
                ka, kb = net_kind(pa["net"], model, cfg), net_kind(pb["net"], model, cfg)
                if "nc" in (ka, kb):
                    continue
                s = sev[tuple(sorted((ka, kb)))]
                what = why[s]
                U = cfg.get("_dc_union")
                if s == 3 and U is not None and U.find(pa["net"]) == U.find(pb["net"]):
                    s, what = 2, "same node through a shunt, inductor or ferrite: a bridge only upsets sensing or filtering"
                limit = gap_power_gnd if s == 3 else gap_other
                if s < 2:
                    continue
                g = poly_gap(pa["poly"], pb["poly"])
                if g > limit:
                    continue
                empty = not fitted(model["parts"][ra], cfg) and not fitted(model["parts"][rb], cfg)
                out.append(dict(a=f"{ra}.{pa['num']}", b=f"{rb}.{pb['num']}", na=pa["net"], nb=pb["net"], empty=empty,
                                gap=round(g, 3), sev=s, why=what, side=sa,
                                x=round((pa["x"] + pb["x"]) / 2, 2), y=round((pa["y"] + pb["y"]) / 2, 2),
                                refs=sorted({ra, rb}), score=s * (0.5 / max(g, 0.05))))
    out.sort(key=lambda r: -r["score"])
    return out


def group_bridges(risks, top=40):
    """One spot per part (or part pair): its pin pairs, the worst gap, the worst severity."""
    spots = {}
    for r in risks:
        key = "+".join(r["refs"])
        s = spots.setdefault(key, dict(refs=r["refs"], pairs=[], gap=r["gap"], sev=r["sev"], score=0.0, x=r["x"],
                                       y=r["y"], side=r["side"], empty=r["empty"]))
        s["pairs"].append(r)
        s["gap"] = min(s["gap"], r["gap"])
        s["sev"] = max(s["sev"], r["sev"])
        s["score"] += r["score"]
    for s in spots.values():
        s["pairs"].sort(key=lambda r: (-r["sev"], r["gap"]))
    out = sorted(spots.values(), key=lambda s: (s["empty"], -s["sev"], -s["score"]))
    return out[:top], len(out)


POLAR_PREFIX = ("D", "LED", "U", "IC", "Q", "Y", "X", "BT", "J", "P", "CN", "SW", "K", "M", "MOD", "A", "T")


def polarity(model, cfg):
    """Every fitted part whose orientation matters, with where pin 1 (or the cathode) sits in the top view."""
    out = []
    for ref, p in sorted(model["parts"].items(), key=lambda kv: natural(kv[0])):
        if not fitted(p, cfg) or ref.startswith(("TP", "H", "MH", "FID", "LOGO", "G", "NT")):
            continue
        pre = re.match(r"[A-Za-z]+", ref).group(0).upper()
        pads = [q for q in p["pads"] if q["poly"]]
        nums = {q["num"] for q in pads}
        fid = p["fpid"].lower()
        polar_cap = pre == "C" and any(k in fid for k in ("cp_", "cpol", "tantal", "elec", "polar"))
        if not (pre in POLAR_PREFIX or polar_cap) or len(nums) < 2:
            continue
        if pre in ("J", "P", "CN", "SW") and not p["tht"] and len(nums) <= 2:
            continue
        pin1 = next((q for q in pads if q["num"] in ("1", "A1", "K", "C")), None)
        if pin1 is None:
            continue
        cx = sum(q["x"] for q in pads) / len(pads)
        cy = sum(q["y"] for q in pads) / len(pads)
        where = compass(pin1["x"] - cx, pin1["y"] - cy)
        diode = pre in ("D", "LED") and len(nums) == 2
        if diode:
            mark = f"cathode (band / K mark) at the {where} end"
        elif polar_cap:
            mark = f"+ (pin 1) at the {where} end; the stripe marks minus"
        elif len(nums) <= 3 and pre in ("Q", "D"):
            mark = f"pin 1 {where}; a 3-pin part turned round shows a pad with no lead"
        else:
            mark = f"pin 1 {where} (dot, bevel or notch on that corner)"
        out.append(dict(ref=ref, value=p["value"], fp=p["fpid"], side=p["side"], x=round(p["x"], 1),
                        y=round(p["y"], 1), pin1=dict(x=round(pin1["x"], 2), y=round(pin1["y"], 2)), where=where,
                        mark=mark, pins=len(nums), pitch=round(pitch(p), 2), diode=diode,
                        rotated=ref in cfg.get("fab_rotated", {})))
    return out


def natural(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def probe_point(model, net, cfg, prefer_side="top"):
    """The easiest place to put a meter probe on a net: a test pad, a through-hole pin, a big passive's pad."""
    best = None
    for ref, p in model["parts"].items():
        for pad in p["pads"]:
            if pad["net"] != net:
                continue
            on_top = pad["top"]
            fit = fitted(p, cfg)
            score = 0
            if ref.startswith("TP"):
                score = 100
            elif ref.startswith(("H", "MH")) and pad["tht"]:
                score = 95
            elif pad["tht"]:
                score = 80 if not fit else 75
            else:
                if not fit:
                    score = 30          # a bare pad of an unfitted part is fine to touch
                n = len({q["num"] for q in p["pads"]})
                area = pad["w"] * pad["h"]
                if n == 2:
                    score = max(score, 40 + min(area, 2.0) * 15)
                else:
                    score = max(score, 10 + min(area, 1.0) * 5)
            if (prefer_side == "top" and not on_top) or (prefer_side == "bottom" and not pad["bottom"]):
                score -= 50
            label = model["parts"][ref]["value"] if ref.startswith("TP") else ""
            cand = (score, ref, pad, label)
            if best is None or cand[0] > best[0] or (cand[0] == best[0] and natural(cand[1]) < natural(best[1])):
                best = cand
    if best is None:
        return None
    score, ref, pad, label = best
    p = model["parts"][ref]
    side = "top" if pad["top"] else "bottom"
    if ref.startswith("TP"):
        what = f"test pad {ref}" + (f" ('{label}')" if label and label != net else "")
    elif pad["tht"]:
        what = f"{ref} pin {pad['num']} ({p['value']})"
    else:
        n = len({q["num"] for q in p["pads"]})
        what = f"{ref} pad {pad['num']} ({p['value']}, {p['fpid'].split('_')[1] if n == 2 and '_' in p['fpid'] else p['fpid']})"
    return dict(net=net, ref=ref, pad=pad["num"], what=what, x=round(pad["x"], 2), y=round(pad["y"], 2), side=side,
                score=score)


def gnd_points(model, cfg, n=6):
    """GND probe points spread over the board: test pads and plated holes first."""
    cands = []
    for ref, p in model["parts"].items():
        for pad in p["pads"]:
            if pad["net"] not in cfg["gnd"] or not pad["top"]:
                continue
            if ref.startswith("TP"):
                s = 100
            elif ref.startswith(("H", "MH")) and pad["tht"]:
                s = 95
            elif pad["tht"]:
                s = 70
            else:
                continue
            cands.append((s, ref, pad))
    if not cands:
        for ref, p in model["parts"].items():
            if len(p["pads"]) == 2 and fitted(p, cfg):
                for pad in p["pads"]:
                    if pad["net"] in cfg["gnd"] and pad["top"]:
                        cands.append((40 + pad["w"] * pad["h"] * 10, ref, pad))
    cands.sort(key=lambda c: (-c[0], natural(c[1])))
    chosen = []
    for s, ref, pad in cands:                    # farthest-point spread among the best kind
        if len(chosen) >= n:
            break
        if all(math.hypot(pad["x"] - c[2]["x"], pad["y"] - c[2]["y"]) > 12 for c in chosen):
            chosen.append((s, ref, pad))
    out = []
    for i, (s, ref, pad) in enumerate(sorted(chosen, key=lambda c: (round(c[2]["y"] / 20), c[2]["x"]))):
        p = model["parts"][ref]
        what = f"test pad {ref}" if ref.startswith("TP") else (f"mounting hole {ref}" if ref.startswith(("H", "MH"))
                                                               else f"{ref} pin {pad['num']} ({p['value']})")
        out.append(dict(id=f"G{i + 1}", ref=ref, pad=pad["num"], what=what, x=round(pad["x"], 2),
                        y=round(pad["y"], 2)))
    return out


def nearest(points, x, y):
    return min(points, key=lambda g: math.hypot(g["x"] - x, g["y"] - y)) if points else None


def photo_windows(model, cfg, items, size=WINDOW_MM):
    """Greedy cover of the close-up items (boxes) with photo windows of `size` mm, top side first."""
    W, H = size
    left = sorted(items, key=lambda it: (it["side"], round(it["box"][1] / (H * 0.8)), it["box"][0]))
    wins = []
    for it in left:
        if any(w["side"] == it["side"] and w["x0"] <= it["box"][0] and it["box"][2] <= w["x1"] and
               w["y0"] <= it["box"][1] and it["box"][3] <= w["y1"] for w in wins):
            continue
        x0 = min(max(it["box"][0] - 2.0, 0), max(model["W"] - W, 0))
        y0 = min(max(it["box"][1] - 2.0, 0), max(model["H"] - H, 0))
        wins.append(dict(side=it["side"], x0=x0, y0=y0, x1=x0 + W, y1=y0 + H, items=[]))
    for it in items:
        for w in wins:
            if w["side"] == it["side"] and w["x0"] <= it["box"][0] and it["box"][2] <= w["x1"] and \
                    w["y0"] <= it["box"][1] and it["box"][3] <= w["y1"]:
                w["items"].append(it)
                break
        else:                                   # bigger than a window: give it its own
            b = it["box"]
            wins.append(dict(side=it["side"], x0=b[0] - 1, y0=b[1] - 1, x1=b[2] + 1, y1=b[3] + 1, items=[it]))
    wins = [w for w in wins if w["items"]]
    for i, w in enumerate(sorted(wins, key=lambda w: (w["side"] != "top", round(w["y0"] / 10), w["x0"]))):
        w["id"] = f"W{i + 1}"
    return sorted(wins, key=lambda w: natural(w["id"]))


# ----------------------------------------------------------------------------------------------- drawing
def render_layers(pcb, out_dir, side, ppm):
    """Mask openings and silkscreen of one side as greyscale masks (KiCad SVG -> Chromium). None if unavailable."""
    cli = os.environ.get("KICAD_CLI") or shutil.which("kicad-cli")
    node = shutil.which("node")
    if not cli or not node:
        return None
    tmp = tempfile.mkdtemp(prefix="arrival_")
    s = "F" if side == "top" else "B"
    svgs = {}
    for name, layers in (("mask", f"{s}.Mask"), ("silk", f"{s}.SilkS")):
        path = os.path.join(tmp, f"{name}.svg")
        args = [cli, "pcb", "export", "svg", "--mode-single", "--layers", f"{layers},Edge.Cuts", "--page-size-mode",
                "2", "--exclude-drawing-sheet", "--black-and-white", "-o", path, pcb]
        if side == "bottom":
            args.insert(5, "--mirror")
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(path):
            return None
        svgs[name] = path
    js = os.path.join(tmp, "rast.js")
    with open(js, "w") as f:
        f.write(RAST_JS)
    jobs = [[svgs[k], os.path.join(tmp, k + ".png")] for k in svgs]
    r = subprocess.run([node, js, str(ppm), json.dumps(jobs)], capture_output=True, text=True, cwd=tmp)
    if r.returncode != 0:
        sys.stderr.write("render: " + r.stderr[-400:] + "\n")
        return None
    from PIL import Image
    return {k: Image.open(os.path.join(tmp, k + ".png")).convert("RGBA") for k in svgs}


RAST_JS = r"""
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const ppm = parseFloat(process.argv[2]);
  const jobs = JSON.parse(process.argv[3]);
  const b = await chromium.launch();
  for (const [svg, out] of jobs) {
    const txt = fs.readFileSync(svg, 'utf8');
    const m = txt.match(/viewBox="([\d.\-]+) ([\d.\-]+) ([\d.]+) ([\d.]+)"/);
    const w = Math.round(parseFloat(m[3]) * ppm), h = Math.round(parseFloat(m[4]) * ppm);
    const p = await b.newPage({ viewport: { width: w, height: h } });
    const data = 'data:image/svg+xml;base64,' + Buffer.from(txt).toString('base64');
    await p.setContent(`<html><body style="margin:0;background:#fff"><img src="${data}" style="width:${w}px;height:${h}px;display:block"></body></html>`);
    await p.waitForTimeout(150);
    await p.screenshot({ path: out });
    await p.close();
  }
  await b.close();
})();
"""


class Canvas:
    """A drawing of one side of the board at `ppm` pixels per mm, with a margin, in board mm coordinates."""

    def __init__(self, model, side="top", ppm=14, margin=6.0, layers=None):
        from PIL import Image, ImageDraw
        self.m, self.side, self.ppm, self.mg = model, side, ppm, margin
        W, H = model["W"], model["H"]
        self.size = (int((W + 2 * margin) * ppm), int((H + 2 * margin) * ppm))
        self.img = Image.new("RGB", self.size, (38, 38, 42))
        d = ImageDraw.Draw(self.img)
        for ring in model["outline"]:
            d.polygon([self.px(x, y) for x, y in ring], fill=(24, 92, 56))
        if layers:
            self._paste_layer(layers.get("mask"), (200, 165, 80))
            self._paste_layer(layers.get("silk"), (238, 238, 238))
        else:
            for p in model["parts"].values():
                for pad in p["pads"]:
                    on = pad["top"] if side == "top" else pad["bottom"]
                    poly = pad["poly"] if side == "top" or not pad.get("poly_b") else pad["poly_b"]
                    if on and poly:
                        d.polygon([self.px(x, y) for x, y in poly], fill=(200, 165, 80))
        self.d = ImageDraw.Draw(self.img, "RGBA")

    def _paste_layer(self, im, colour):
        from PIL import Image, ImageOps
        if im is None:
            return
        g = ImageOps.invert(im.convert("L"))      # black ink on white -> mask
        W, H = self.m["W"], self.m["H"]
        g = g.resize((int(W * self.ppm), int(H * self.ppm)))
        g = g.point(lambda v: 255 if v > 90 else int(v * 2.8))
        solid = Image.new("RGB", g.size, colour)
        self.img.paste(solid, (int(self.mg * self.ppm), int(self.mg * self.ppm)), g)

    def px(self, x, y):
        if self.side == "bottom":
            x = self.m["W"] - x
        return ((x + self.mg) * self.ppm, (y + self.mg) * self.ppm)

    def font(self, size):
        from PIL import ImageFont
        for f in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arialbd.ttf"):
            try:
                return ImageFont.truetype(f, size)
            except OSError:
                continue
        return ImageFont.load_default()

    def badge(self, x, y, text, fill=(220, 30, 30), fg=(255, 255, 255), r=None, leader=None):
        r = r or max(9, int(self.ppm * 0.9))
        X, Y = self.px(x, y)
        if leader:
            LX, LY = self.px(*leader)
            self.d.line([LX, LY, X, Y], fill=fill + (255,), width=max(2, self.ppm // 6))
            self.d.ellipse([LX - 3, LY - 3, LX + 3, LY + 3], fill=fill + (255,))
        f = self.font(int(r * 1.1))
        tw = self.d.textlength(text, font=f)
        w = max(2 * r, tw + r * 0.8)
        self.d.rounded_rectangle([X - w / 2, Y - r, X + w / 2, Y + r], radius=r, fill=fill + (235,),
                                 outline=(0, 0, 0, 255), width=2)
        self.d.text((X, Y), text, fill=fg, font=f, anchor="mm")

    def ring(self, x, y, rad_mm, colour, width=3):
        X, Y = self.px(x, y)
        r = rad_mm * self.ppm
        self.d.ellipse([X - r, Y - r, X + r, Y + r], outline=colour, width=width)

    def rect(self, box, colour, width=3, label=None):
        (x0, y0), (x1, y1) = self.px(box[0], box[1]), self.px(box[2], box[3])
        x0, x1 = min(x0, x1), max(x0, x1)
        self.d.rectangle([x0, y0, x1, y1], outline=colour, width=width)
        if label:
            f = self.font(max(14, self.ppm))
            self.d.text((x0 + 4, y0 + 2), label, fill=colour, font=f)

    def text(self, x, y, s, colour=(255, 255, 255), size=None, anchor="mm"):
        X, Y = self.px(x, y)
        f = self.font(size or max(10, int(self.ppm * 0.8)))
        self.d.text((X, Y), s, fill=colour, font=f, anchor=anchor, stroke_width=2, stroke_fill=(0, 0, 0))

    def title(self, s):
        f = self.font(max(16, int(self.ppm * 1.2)))
        self.d.text((10, 8), s, fill=(255, 255, 255), font=f)

    def save(self, path):
        self.img.save(path)


# ----------------------------------------------------------------------------------------------- the pack
def fab_bom_problems(model, cfg):
    """(refs in the fab BOM that are not on the board, orphans): an orphan is a part fitted in the design (not DNP, not
    pad-only) that is in neither the fab's assembly BOM nor the owner's lists ('not_fitted', 'fit_before_power'), so
    nobody fits it. mother_hat rev B's R3 and R18 were orphans: its BOM script marked their line DNP. Empty without a
    fab BOM."""
    fab = cfg.get("_fab_refs")
    if fab is None:
        return [], []
    unknown = sorted(fab - set(model["parts"]), key=natural)
    orphans = [r for r, p in sorted(model["parts"].items(), key=lambda kv: natural(kv[0]))
               if p["pads"] and not p["dnp"] and not p["nobom"] and r not in fab
               and r not in cfg["not_fitted"] and r not in cfg.get("fit_before_power", {})]
    return unknown, orphans


def resolve_names(cfg, nets):
    """inspect.json may name a net bare ('BAT_CONN' for Eeschema's local '/BAT_CONN'): map every net name in it to the
    board's own spelling. A name that is on the board as written, or matches no net or more than one, is left alone
    (the missing-net check then reports it)."""
    by_bare = {}
    for n in nets:
        by_bare.setdefault(NN.bare(n), []).append(n)

    def fix(name):
        if name in nets:
            return name
        hits = by_bare.get(NN.bare(name), [])
        return hits[0] if len(hits) == 1 else name
    cfg["gnd"] = [fix(g) for g in cfg["gnd"]]
    cfg["pairs"] = [[fix(a), fix(b)] for a, b in cfg.get("pairs", [])]
    cfg["rails"] = [fix(n) for n in cfg.get("rails", [])]
    cfg["not_power"] = [fix(n) for n in cfg.get("not_power", [])]
    for key in ("net_notes", "min_ohm", "measured_ohm"):
        cfg[key] = {fix(k): v for k, v in cfg.get(key, {}).items()}
    for st in cfg.get("power", []):
        st["expect"] = {fix(k): v for k, v in st.get("expect", {}).items()}
        st["probe_at"] = {fix(k): v for k, v in st.get("probe_at", {}).items()}
    return cfg


def build(board_dir, pcb=None, cfg_path=None, out=None, render=True):
    cfg_path = cfg_path or os.path.join(board_dir, "inspect.json")
    if not os.path.exists(cfg_path):
        raise SystemExit(f"arrival: {cfg_path} is missing. Run it through the pipeline, which writes a default one for a "
                         f"board without it: python pipeline/pcb.py {board_dir} arrival   (docs/10 section 1)")
    with open(cfg_path) as f:
        cfg = json.load(f)
    cfg.setdefault("gnd", ["GND"])
    if isinstance(cfg["gnd"], str):
        cfg["gnd"] = [cfg["gnd"]]
    cfg.setdefault("not_fitted", {})
    cfg["_fab_refs"] = read_fab_bom(os.path.join(board_dir, cfg["fab_bom"])) if cfg.get("fab_bom") else None
    cfg.setdefault("fit_before_power", {})
    if pcb is None:
        pcb = cfg.get("pcb")
        pcb = os.path.join(board_dir, pcb) if pcb else None
    if pcb is None:
        cands = [f for f in os.listdir(board_dir) if f.endswith(".kicad_pcb")]
        if len(cands) != 1:
            sys.exit(f"arrival: name the board file (--pcb or inspect.json 'pcb'): found {cands}")
        pcb = os.path.join(board_dir, cands[0])
    out = out or os.path.join(board_dir, "arrival")
    os.makedirs(os.path.join(out, "windows"), exist_ok=True)
    model = load_board(pcb)
    resolve_names(cfg, {pad["net"] for p in model["parts"].values() for pad in p["pads"] if pad["net"]})
    rails_in_steps = []
    for st in cfg.get("power", []):
        rails_in_steps += list(st.get("expect", {}))
    cfg["_rail_names"] = set(rails_in_steps) | set(cfg.get("rails", []))
    cfg["_classes_used"] = any(c in POWER_CLASSES for c in model["netclass"].values())
    board = cfg.get("board") or os.path.splitext(os.path.basename(pcb))[0]
    problems = []
    for ref in list(cfg["not_fitted"]) + list(cfg.get("fab_rotated", {})):
        if ref not in model["parts"]:
            problems.append(f"inspect.json names {ref}, which is not on the board")
    for st in cfg.get("power", []):
        for net in st.get("expect", {}):
            if not any(p["net"] == net for part in model["parts"].values() for p in part["pads"]):
                problems.append(f"power step '{st.get('title')}' expects net {net}, which is not on the board")

    # --- nets: every power net, grouped by what the resistor-only network joins
    all_nets = sorted({pad["net"] for p in model["parts"].values() for pad in p["pads"]
                       if pad["net"] and not pad["net"].startswith("unconnected")}, key=natural)
    U, edges, net_notes, joins = dc_network(model, cfg, "arrival")
    cfg["_dc_union"] = U
    cfg["_power_roots"] = {U.find(n) for n in all_nets if is_power(n, model["netclass"], cfg)} - {U.find(g) for g in cfg["gnd"]}
    Uf, edges_f, _, _ = dc_network(model, cfg, "full")
    gnd = cfg["gnd"][0]
    power_nets = [n for n in all_nets if is_power(n, model["netclass"], cfg)]
    order = []
    for st in cfg.get("power", []):
        for n in st.get("expect", {}):
            if n not in order:
                order.append(n)
    order += [n for n in power_nets if n not in order]
    groups, probe_nets = {}, []
    for n in order:
        root = U.find(n)
        if U.find(gnd) == root:
            groups.setdefault(root, []).append(n)
            continue
        if root in groups:
            groups[root].append(n)
            continue
        groups[root] = [n]
        probe_nets.append(n)
    joined_by = {}
    for ref, nets in joins.items():
        for n in nets:
            joined_by.setdefault(n, []).append(ref)

    gpts = gnd_points(model, cfg)
    probes = []
    for i, n in enumerate(probe_nets):
        pt = probe_point(model, n, cfg)
        if pt is None:
            problems.append(f"no probe point on {n}")
            continue
        r = effective_resistance(U, edges, n, gnd)
        rf = effective_resistance(Uf, edges_f, n, gnd)
        g = nearest(gpts, pt["x"], pt["y"])
        same = [m for m in groups[U.find(n)] if m != n]
        lo = cfg.get("min_ohm", {}).get(n, SHORT_OHM)
        meas = cfg.get("measured_ohm", {}).get(n)
        if meas:
            mo = meas.get("ohm", meas) if isinstance(meas, dict) else meas
            mo = [float(v) for v in (mo if isinstance(mo, (list, tuple)) else [mo])]
            meas = dict(ohm=[min(mo), max(mo)], note=meas.get("note", "") if isinstance(meas, dict) else "")
        probes.append(dict(id=f"P{len(probes) + 1}", net=n, point=pt, gnd=g["id"] if g else None, r_expect=r,
                           r_full=rf, short_below=lo, same_node=same, measured=meas or None,
                           via=sorted({x for m in [n] + same for x in joined_by.get(m, [])}, key=natural),
                           sets=resistor_path(U, edges, n, gnd), note=cfg.get("net_notes", {}).get(n, "")))
    # rail-to-rail pairs: given ones, plus every pair of supplies with pads close enough to bridge
    risks = bridge_risks(model, cfg)
    pair_set = []
    for a, b2 in cfg.get("pairs", []):
        pair_set.append((a, b2, "given"))
    for rk in risks:
        if rk["sev"] == 3 and gnd not in (rk["na"], rk["nb"]):
            a, b2 = U.find(rk["na"]), U.find(rk["nb"])
            if a != b2:
                key = tuple(sorted((rk["na"], rk["nb"])))
                if not any(tuple(sorted((x[0], x[1]))) == key for x in pair_set):
                    pair_set.append((key[0], key[1], f"{rk['a']} / {rk['b']} {rk['gap']} mm apart"))
    pairs = []
    pid = {p["net"]: p for p in probes}
    rep = {}
    for p in probes:
        for m in [p["net"]] + p["same_node"]:
            rep[m] = p
    for a, b2, why in pair_set:
        if a not in rep or b2 not in rep or rep[a] is rep[b2]:
            continue
        r = effective_resistance(U, edges, a, b2)
        pairs.append(dict(id=f"X{len(pairs) + 1}", a=rep[a]["id"], b=rep[b2]["id"], na=a, nb=b2, r_expect=r,
                          why=why))
    # --- power-on steps
    vchecks, steps = [], []
    for si, st in enumerate(cfg.get("power", [])):
        sv = []
        for net, exp in st.get("expect", {}).items():
            p = rep.get(net)
            pt = p["point"] if p and p["net"] == net else probe_point(model, net, cfg)
            at = st.get("probe_at", {}).get(net)          # "C8.1": measure there instead (the far end of a rail)
            if at:
                ref, num = at.split(".", 1)
                q = next((x for x in model["parts"].get(ref, {}).get("pads", []) if x["num"] == num), None)
                if q is None or q["net"] != net:
                    problems.append(f"power step '{st.get('title')}': probe_at {at} is not a pad on {net}")
                else:
                    pp = model["parts"][ref]
                    pt = dict(net=net, ref=ref, pad=num, what=f"{ref} pad {num} ({pp['value']})", x=round(q["x"], 2),
                              y=round(q["y"], 2), side="top" if q["top"] else "bottom", score=0)
            vid = f"V{len(vchecks) + 1}"
            if isinstance(exp, str) and exp.lower() == "off":
                rng, kind = [None, 0.3], "off"
            elif isinstance(exp, (list, tuple)):
                rng, kind = [float(exp[0]), float(exp[1])], "range"
            elif isinstance(exp, dict):
                rng, kind = [exp.get("lo"), exp.get("hi")], exp.get("kind", "range")
            else:
                rng, kind = [None, None], "note"
            vc = dict(id=vid, step=si + 1, net=net, kind=kind, range=rng, note=exp if kind == "note" else "",
                      point=pt, probe=p["id"] if p and not at and p["point"]["ref"] == pt["ref"] else None)
            vchecks.append(vc)
            sv.append(vid)
        cur = None
        if st.get("idle_ma"):
            cur = dict(id=f"I{si + 1}", step=si + 1, range=[st["idle_ma"][0] / 1000, st["idle_ma"][1] / 1000])
        inp = next((v["id"] for v in vchecks if v["step"] == si + 1 and v["net"] == st.get("input")), None)
        if st.get("input") and inp is None:
            problems.append(f"power step '{st.get('title')}': input {st['input']} is not one of its expect nets")
        steps.append(dict(n=si + 1, title=st.get("title", ""), how=st.get("how", ""), supply=st.get("supply", ""),
                          limit_ma=st.get("limit_ma"), idle=cur, checks=sv, note=st.get("note", ""), input=inp))

    # --- visual: polarity, bridges, photo windows
    pol = polarity(model, cfg)
    spots, n_spots = group_bridges(risks)
    for i, s in enumerate(spots):
        s["id"] = f"B{i + 1}"
    fine = []
    for ref, p in model["parts"].items():
        if not fitted(p, cfg) or ref.startswith(("TP", "H", "MH", "FID")):
            continue
        n = len({q["num"] for q in p["pads"]})
        pt = pitch(p)
        if n >= 4 and pt <= 0.8 or ref in cfg.get("fab_rotated", {}):
            fine.append(ref)
    small_polar = [x["ref"] for x in pol if x["diode"] or x["pins"] <= 3]
    items, seen = [], set()
    for ref in sorted(set(fine) | set(small_polar) | {r for s in spots for r in s["refs"]}, key=natural):
        p = model["parts"][ref]
        if not fitted(p, cfg) and not p["tht"]:
            continue
        items.append(dict(ref=ref, side=p["side"], box=part_box(p)))
    wins = photo_windows(model, cfg, items, tuple(cfg.get("photo_window_mm", WINDOW_MM)))
    absent = sorted([r for r, p in model["parts"].items() if p["pads"] and not fitted(p, cfg) and not p["nobom"]
                     and not r.startswith(("TP", "H", "MH", "FID", "LOGO", "NT"))], key=natural)
    unknown, orphans = fab_bom_problems(model, cfg)
    problems += [f"the fab BOM lists {r}, which is not on the board" for r in unknown]
    problems += [f"{r} ({model['parts'][r]['value']}) is fitted in the design but is in neither the fab BOM nor the "
                 f"owner's fit list: nobody fits it" for r in orphans]
    present = [r for r, p in model["parts"].items() if fitted(p, cfg) and p["pads"] and
               not r.startswith(("TP", "H", "MH", "FID", "LOGO", "NT", "G"))]
    sides = {"top": sum(model["parts"][r]["side"] == "top" for r in present),
             "bottom": sum(model["parts"][r]["side"] == "bottom" for r in present)}

    data = dict(board=board, rev=cfg.get("rev", ""), pcb=os.path.relpath(pcb, board_dir), size_mm=[round(model["W"], 2),
                round(model["H"], 2)], origin_note="x from the left edge, y down from the top edge, board seen from the top",
                gnd_points=gpts, probes=probes, pairs=pairs, power_steps=steps, vchecks=vchecks, bridge_spots=[
                    dict(id=s["id"], refs=s["refs"], gap=s["gap"], sev=s["sev"], x=s["x"], y=s["y"], side=s["side"],
                         empty=s["empty"],
                         pairs=[dict(a=r["a"], b=r["b"], na=r["na"], nb=r["nb"], gap=r["gap"], why=r["why"])
                                for r in s["pairs"]])
                    for s in spots], bridge_spots_total=n_spots, polarity=pol, windows=[
                    dict(id=w["id"], side=w["side"], box=[round(w["x0"], 1), round(w["y0"], 1), round(w["x1"], 1),
                                                          round(w["y1"], 1)], refs=[i["ref"] for i in w["items"]])
                    for w in wins], absent=absent, orphans=orphans, fit_before_power=cfg["fit_before_power"],
                fitted_count=sides, net_notes=net_notes, problems=problems,
                cfg=os.path.relpath(cfg_path, board_dir))
    with open(os.path.join(out, "arrival.json"), "w") as f:
        json.dump(data, f, indent=1, default=lambda o: None if isinstance(o, float) and math.isinf(o) else o)

    # --- drawings
    layers = {s: (render_layers(pcb, out, s, 24) if render else None) for s in ("top", "bottom")}
    draw_probe_map(model, data, layers, out, board)
    draw_visual_map(model, data, layers, out, board, wins)
    draw_windows(model, data, layers, out, wins)
    write_md(model, cfg, data, out, board)
    return data


def draw_probe_map(model, data, layers, out, board):
    for side in ("top", "bottom"):
        pts = [p for p in data["probes"] if p["point"]["side"] == side]
        if side == "bottom" and not pts:
            continue
        c = Canvas(model, side, ppm=14, layers=layers.get(side))
        c.title(f"{board} {data['rev']}: probe points, {side} side" + (" (seen from below)" if side == "bottom" else ""))
        if side == "top":
            for g in data["gnd_points"]:
                c.badge(g["x"], g["y"], g["id"], fill=(20, 20, 20))
        for p in pts:
            q = p["point"]
            c.ring(q["x"], q["y"], 0.6, (255, 60, 60), 3)
            off = (q["x"] + (2.2 if q["x"] < model["W"] - 4 else -2.2), q["y"] - 2.0)
            c.badge(off[0], off[1], p["id"], fill=(210, 30, 30), leader=(q["x"], q["y"]))
        c.save(os.path.join(out, f"map_probe_{side}.png"))


def draw_visual_map(model, data, layers, out, board, wins):
    for side in ("top", "bottom"):
        pol = [x for x in data["polarity"] if x["side"] == side]
        sp = [s for s in data["bridge_spots"] if s["side"] == side]
        ws = [w for w in wins if w["side"] == side]
        if side == "bottom" and not (pol or sp or ws):
            continue
        c = Canvas(model, side, ppm=18, layers=layers.get(side))
        c.title(f"{board} {data['rev']}: pin 1 / cathode (red dots), bridge risks B, photo windows W, {side} side")
        for w in ws:
            c.rect((w["x0"], w["y0"], w["x1"], w["y1"]), (90, 200, 255), 3, label=w["id"])
        for x in pol:
            c.ring(x["pin1"]["x"], x["pin1"]["y"], 0.28, (255, 40, 40), 4)
            if x["rotated"]:
                c.ring(x["x"], x["y"], 2.2, (255, 0, 255), 4)
        for s in sp:
            c.ring(s["x"], s["y"], 0.9, (255, 210, 0), 3)
            c.badge(s["x"] + 1.8, s["y"] + 1.8, s["id"], fill=(240, 190, 0), fg=(0, 0, 0), r=10)
        c.save(os.path.join(out, f"map_visual_{side}.png"))


def draw_windows(model, data, layers, out, wins):
    from PIL import Image
    ppm = 40
    big = {}
    for w in wins:
        side = w["side"]
        if side not in big:
            big[side] = Canvas(model, side, ppm=ppm, margin=2.0, layers=layers.get(side))
            c = big[side]
            for p in model["parts"].values():
                if p["side"] != side or not p["pads"] or p["ref"].startswith(("TP", "H", "MH")):
                    continue
                bx = part_box(p)
                if p["ref"] in data_absent(data):
                    c.rect(bx, (140, 140, 140), 1)
                c.text((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2, p["ref"], colour=(120, 230, 255), size=16)
            for x in data["polarity"]:
                if x["side"] == side:
                    c.ring(x["pin1"]["x"], x["pin1"]["y"], 0.18, (255, 40, 40), 4)
            for s in data["bridge_spots"]:
                if s["side"] == side:
                    for pr in s["pairs"][:6]:
                        pass
                    c.ring(s["x"], s["y"], 0.6, (255, 210, 0), 3)
                    c.text(s["x"] + 1.0, s["y"] + 1.0, s["id"], colour=(255, 210, 0), size=18)
        c = big[side]
        x0, y0 = c.px(w["x0"], w["y0"])
        x1, y1 = c.px(w["x1"], w["y1"])
        box = (int(min(x0, x1)), int(min(y0, y1)), int(max(x0, x1)), int(max(y0, y1)))
        crop = c.img.crop(box)
        from PIL import ImageDraw
        d = ImageDraw.Draw(crop)
        d.rectangle([0, 0, crop.size[0], 34], fill=(0, 0, 0))
        d.text((8, 6), f"{w['id']} ({side}): {', '.join(i['ref'] for i in w['items'])}"[:110], fill=(255, 255, 255),
               font=c.font(20))
        crop.save(os.path.join(out, "windows", f"{w['id']}.png"))


def data_absent(data):
    return set(data["absent"])


def write_md(model, cfg, data, out, board):
    L = []
    rev = data["rev"]
    W, H = data["size_mm"]
    L.append(f"# {board} rev {rev}: arrival inspection" if rev else f"# {board}: arrival inspection")
    L.append("")
    L.append(f"Generated by `pipeline/engine/arrival.py` from `{data['pcb']}` and `{data['cfg']}`. Do not edit: change "
             f"`inspect.json` (or the board) and run it again. The procedure behind it is the playbook's "
             f"`docs/10-arrival-inspection.md`.")
    L.append("")
    L.append(f"Board {W:g} x {H:g} mm. Positions are mm from the left edge (x) and down from the top edge (y), board "
             f"seen from the top; the bottom map is drawn as seen from below.")
    if cfg.get("arrival_state"):
        L.append("")
        L.append(f"**As it arrives:** {cfg['arrival_state']}")
    if data["problems"]:
        L.append("")
        L.append("**STOP: problems found while making this sheet (fix or explain each before the board is "
                 "powered):**")
        L.append("")
        L += [f"- {p}" for p in data["problems"]]
    L.append("")
    L.append("Report readings in the thread as `<check> <value>` lines (`P3 51.2k`, `V2 5.13`, `I1 18mA`, `X1 OL`), "
             "one board at a time with a `board 1` / `board 2` line first. Stop at the first FAIL.")

    # ---- step 0: bare boards
    L += ["", "## 0. Bare boards (if any came unassembled)", "",
          "A bare board has no parts, so every supply should read open to GND and to every other supply. This "
          "separates a fab fault from an assembly fault before anything is fitted. Meter on its highest resistance "
          "range, red on the P point, black on the G point.", "",
          "| Check | Net | Red on | Black on | Pass |", "|---|---|---|---|---|"]
    for p in data["probes"]:
        L.append(f"| {p['id']}b | {p['net']} | {p['point']['what']} | {p['gnd']} | open (OL, over 20 M) |")
    for x in data["pairs"]:
        L.append(f"| {x['id']}b | {x['na']} to {x['nb']} | {x['a']} | {x['b']} | open |")

    # ---- step 1: visual
    L += ["", "## 1. Under the camera (before any power or soldering)", ""]
    nfit = data["fitted_count"]
    L.append(f"Parts the fab should have fitted: {nfit['top']} on top, {nfit['bottom']} on the bottom. "
             f"Pads that should be empty now ({len(data['absent'])}): {', '.join(data['absent']) or 'none'}.")
    L += ["", "**1a. Whole board.** One photo of each side, straight down, the board filling the frame, even light, no "
          "flash glare (a phone is fine: about 40 pixels per mm). Check against `map_visual_top.png`: every part "
          "present, nothing on the pads that should be empty, no part lifted, shifted or standing on end (0402 "
          "tombstones), no solder balls, no scratched or burnt copper, silkscreen readable.", ""]
    rot = cfg.get("fab_rotated", {})
    if rot:
        L.append("**1b. Parts the fab's preview showed turned.** Check these first (magenta rings on the map):")
        L.append("")
        L.append("| Part | Value | Pin 1 should be | What happened |")
        L.append("|---|---|---|---|")
        for x in data["polarity"]:
            if x["rotated"]:
                L.append(f"| {x['ref']} | {x['value']} | {x['mark']} | {rot.get(x['ref'], '')} |")
        L.append("")
    L.append("**1c. Close-ups.** One photo per window (a phone in macro mode about 10 cm away, or a USB microscope), "
             "framed like `windows/W<n>.png`. Check each part's pin 1 or cathode against the red dot, and every "
             "yellow B spot for a bridge.")
    L.append("")
    L.append("| Window | Side | Parts to check |")
    L.append("|---|---|---|")
    for w in data["windows"]:
        L.append(f"| {w['id']} | {w['side']} | {', '.join(w['refs'])} |")
    L += ["", f"**1d. Bridge risks** (the {len(data['bridge_spots'])} worst of {data['bridge_spots_total']} spots "
              f"where pads of different supplies, or a supply and a pin, sit close; each is a yellow B on the maps):",
          "", "| Spot | Where | Pins and nets | Gap | A bridge would |", "|---|---|---|---|---|"]
    for s in data["bridge_spots"]:
        prs = "; ".join(f"{r['a']} {NN.bare(r['na'])} / {r['b']} {NN.bare(r['nb'])}" for r in s["pairs"][:3])
        if len(s["pairs"]) > 3:
            prs += f"; +{len(s['pairs']) - 3} more"
        why = "short a supply" if s["sev"] == 3 else s["pairs"][0].get("why", "put a supply on a pin")
        if s["empty"]:
            why += " (pads empty now: look for solder blobs; check again when the part goes on)"
        L.append(f"| {s['id']} | {', '.join(s['refs'])} ({s['side']}, {s['x']:.1f}, {s['y']:.1f}) | {prs} | "
                 f"{s['gap']:.2f} mm | {why} |")
    L += ["", "**1e. Orientation of every polarised part** (red dot on the maps = pin 1 or cathode):", "",
          "| Part | Value | Side | At (x, y) | Check |", "|---|---|---|---|---|"]
    for x in data["polarity"]:
        L.append(f"| {x['ref']} | {x['value']} | {x['side']} | {x['x']:.1f}, {x['y']:.1f} | {x['mark']} |")

    if data["fit_before_power"]:
        L += ["", "**1f. Fit these before any power** (they are not on the board as it arrives, and the board needs "
                  "them; steps 2 and 3 assume they are on):", "", "| Part | Value | At (x, y) | Why |", "|---|---|---|---|"]
        for r, why in data["fit_before_power"].items():
            p = model["parts"][r]
            L.append(f"| {r} | {p['value']} ({p['fpid'].split(':')[-1]}) | {p['x']:.1f}, {p['y']:.1f} | {why} |")
    # ---- step 2: resistance
    L += ["", "## 2. Power off: resistance to GND", "",
          "Nothing connected, meter on auto range, red lead on the P point, black on its G point. Big capacitors make "
          "the reading climb: wait about 10 s and report the value it settles at (or `OL`). Do both assembled boards: "
          "the same point on two good boards reads within about 20 %.", "",
          "The expected value is what the board's resistors alone give (ICs, diodes and capacitors left out). A "
          "healthy board reads that value or lower, because the chips on the rail add their own paths; a reading "
          "**above** it means a resistor on that rail is missing or not soldered.", "",
          "| Check | Net | Red on (x, y) | Black on | Resistors only | Pass | Notes |", "|---|---|---|---|---|---|---|"]
    for p in data["probes"]:
        q = p["point"]
        rng = pass_text(p)
        extra = []
        if p["same_node"]:
            extra.append("also " + ", ".join(NN.bare(n) for n in p["same_node"]) + (
                f" (through {', '.join(p['via'])})" if p["via"] else ""))
        if p["sets"]:
            extra.append("set by " + "; ".join(p["sets"]))
        if p["r_full"] is not None and p["r_expect"] is not None and not (
                (math.isinf(p["r_full"]) and math.isinf(p["r_expect"])) or
                (not math.isinf(p["r_full"]) and not math.isinf(p["r_expect"]) and
                 abs(p["r_full"] - p["r_expect"]) < 0.01 * max(p["r_expect"], 1))):
            extra.append(f"once every part is fitted: {fmt_ohm(p['r_full'])}")
        if p.get("measured"):
            m = p["measured"]
            extra.append(f"measured {fmt_ohm(m['ohm'][0])}" + (f" to {fmt_ohm(m['ohm'][1])}" if m["ohm"][1] != m["ohm"][0] else "")
                         + (f": {m['note']}" if m.get("note") else ""))
        if p["note"]:
            extra.append(p["note"])
        side = "" if q["side"] == "top" else " (bottom)"
        L.append(f"| {p['id']} | {NN.bare(p['net'])} | {q['what']}{side} ({q['x']:.1f}, {q['y']:.1f}) | {p['gnd']} | "
                 f"{fmt_ohm(p['r_expect'])} | {rng} | {'. '.join(extra)} |")
    if data["pairs"]:
        L += ["", "**Supply to supply** (red on the first point, black on the second):", "",
              "| Check | Between | Resistors only | Pass | Why |", "|---|---|---|---|---|"]
        for x in data["pairs"]:
            L.append(f"| {x['id']} | {x['a']} {NN.bare(x['na'])} and {x['b']} {NN.bare(x['nb'])} | "
                     f"{fmt_ohm(x['r_expect'])} | over 100 ohm, and the same on both boards | {x['why']} |")
    L += ["", "**Diode test (optional, when a reading is low):** meter on diode, **red on G, black on P**. Chips "
              "on the rail show their protection diodes at about 0.3 to 0.8 V; under 0.15 V is a short; OL means "
              "nothing with a diode is fitted on that rail. Report as `D<n> <volts>`."]

    # ---- step 3: first power
    L += ["", "## 3. First power (current-limited bench supply)", "",
          "Only after every step 2 check passes. Set the voltage and the current limit **before** connecting, "
          "then switch on and read the supply's current within a second: at the limit, switch off and go back to "
          "step 2. Measure each V point to its nearest G point.", ""]
    for st in data["power_steps"]:
        L.append(f"### 3.{st['n']} {st['title']}")
        L.append("")
        if st["supply"]:
            L.append(f"- Supply: {st['supply']}" + (f", current limit {st['limit_ma']} mA" if st["limit_ma"] else ""))
        if st["how"]:
            L.append(f"- How: {st['how']}")
        if st["idle"]:
            lo, hi = st["idle"]["range"]
            L.append(f"- {st['idle']['id']}: supply current after 5 s: pass {lo * 1000:g} to {hi * 1000:g} mA")
        if st["note"]:
            L.append(f"- {st['note']}")
        L += ["", "| Check | Net | Probe at (x, y) | Pass |", "|---|---|---|---|"]
        for vid in st["checks"]:
            v = next(c for c in data["vchecks"] if c["id"] == vid)
            q = v["point"] or {}
            at = (f"{v['probe']} " if v["probe"] else "") + f"{q.get('what', '?')} ({q.get('x', 0):.1f}, {q.get('y', 0):.1f})"
            L.append(f"| {vid} | {NN.bare(v['net'])} | {at} | {vpass_text(v)} |")
        L.append("")
    L += ["After five minutes powered: touch-test or IR-read every regulator and inductor; anything too hot to hold a "
          "finger on (about 60 C) at idle is a fault.", ""]
    L += ["## 4. Then the test firmware", "",
          cfg.get("test_code", "Run the board's bring-up test code (pass or fail per part and per net)."),
          "", "Only after steps 0 to 3 pass: the owner fits the hand-fit parts, then runs the test code, and "
              "every FAIL goes back to this sheet's probe points. Record every reading and finding in the board's "
              "dated bring-up log."]
    if data["net_notes"]:
        L += ["", "## Notes on the resistor model", ""] + [f"- {n}" for n in data["net_notes"]]
    with open(os.path.join(out, f"ARRIVAL_{board}.md"), "w") as f:
        f.write("\n".join(L) + "\n")


def measured_band(p):
    """(low, high) a healthy board reads at a point that good boards have been measured at (inspect.json
    'measured_ohm'), or None. The chips on a rail load it below the resistors alone, by an amount only a
    measurement gives: the first good boards set the range for the rest, as they set the idle current."""
    m = p.get("measured")
    if not m or not m.get("ohm"):
        return None
    return m["ohm"][0] * (1 - MEASURED_TOL), m["ohm"][1] * (1 + MEASURED_TOL)


def pass_text(p):
    r, lo = p["r_expect"], p["short_below"]
    band = measured_band(p)
    if band:
        return f"{fmt_ohm(band[0])} to {fmt_ohm(band[1])} (measured on good boards); under {fmt_ohm(lo)} = short"
    if r is None or math.isinf(r):
        return f"over {fmt_ohm(LOW_OHM)} (often climbing to open); under {fmt_ohm(lo)} = short"
    hi = r * 1.1 + 2
    low = min(LOW_OHM, 0.5 * r)
    if low <= lo:
        return f"{fmt_ohm(lo)} to {fmt_ohm(hi)}"
    return f"{fmt_ohm(low)} to {fmt_ohm(hi)}; under {fmt_ohm(lo)} = short"


def vpass_text(v):
    lo, hi = v["range"]
    if v["kind"] == "off":
        return "off: under 0.3 V"
    if v["kind"] == "note":
        return str(v["note"])
    return f"{lo:g} to {hi:g} V"


# ----------------------------------------------------------------------------------------------- scoring readings
def verdict_r(p, val):
    r, lo = p["r_expect"], p.get("short_below", SHORT_OHM)
    r = math.inf if r is None else r
    if val < lo:
        return "FAIL", "short: stop, no power"
    band = measured_band(p)
    if band:
        if val < band[0]:
            return "CHECK", f"lower than good boards measured ({fmt_ohm(p['measured']['ohm'][0])}): something extra loads the rail"
        if val > band[1]:
            return "CHECK", f"higher than good boards measured ({fmt_ohm(p['measured']['ohm'][1])}): a part on the rail may be missing or open"
        return "PASS", ""
    if not math.isinf(r) and val > r * 1.1 + 2:
        return "CHECK", f"higher than the resistors alone ({fmt_ohm(r)}): one of them is missing or open"
    if val < min(LOW_OHM, 0.5 * r if not math.isinf(r) else LOW_OHM):
        return "CHECK", "low: compare with the other board; find what loads the rail if they differ"
    return "PASS", ""


def input_shift(data, vals):
    """{check id: (volts, measured input)} for a power step that names its input net: a bench supply a little off its
    nominal (a 12 V brick at 12.19 V) moves every rail that follows the input by the same amount, so those ranges move
    with it. A rail follows the input when its range has the input's upper bound; the input itself passes within 5 %
    of its nominal (its range centre). Rails behind a regulator keep their own ranges."""
    by = {v["id"]: v for v in data["vchecks"]}
    out = {}
    for st in data["power_steps"]:
        inp = by.get(st.get("input"))
        if not inp or inp["kind"] != "range" or inp["id"] not in vals:
            continue
        val = parse_value(vals[inp["id"]], "v")
        lo, hi = inp["range"]
        mid = (lo + hi) / 2
        if val is None or math.isinf(val) or abs(val - mid) > 0.05 * mid:
            continue                                        # no reading, or the supply is off: judge as written
        d = val - mid if not lo <= val <= hi else 0.0
        if not d:
            continue
        for cid in st["checks"]:
            c = by[cid]
            if c["kind"] == "range" and c["range"][1] is not None and abs(c["range"][1] - hi) < 1e-6:
                out[cid] = (d, val)
    return out


def score(board_dir, readings, out=None):
    out = out or os.path.join(board_dir, "arrival")
    with open(os.path.join(out, "arrival.json")) as f:
        data = json.load(f)
    for p in data["probes"]:
        p["r_expect"] = math.inf if p["r_expect"] is None else p["r_expect"]
    for x in data["pairs"]:
        x["r_expect"] = math.inf if x["r_expect"] is None else x["r_expect"]
    by = {p["id"]: ("P", p) for p in data["probes"]}
    by.update({p["id"] + "b": ("Pb", p) for p in data["probes"]})
    by.update({x["id"]: ("X", x) for x in data["pairs"]})
    by.update({x["id"] + "b": ("Xb", x) for x in data["pairs"]})
    by.update({v["id"]: ("V", v) for v in data["vchecks"]})
    by.update({s["idle"]["id"]: ("I", s["idle"]) for s in data["power_steps"] if s["idle"]})
    by.update({"D" + p["id"][1:]: ("D", p) for p in data["probes"]})
    boards, cur = {}, "1"
    with open(readings) as f:
        for line in f:
            line = line.split("#")[0].strip()
            if not line:
                continue
            m = re.match(r"(?i)board\s*(\S+)", line)
            if m:
                cur = m.group(1)
                continue
            m = re.match(r"(?i)\s*([A-Z]+\d+b?)\s*[:=]?\s*(.+)$", line)
            if not m:
                continue
            boards.setdefault(cur, {})[m.group(1).upper().rstrip("B") + ("b" if m.group(1).endswith(("b", "B"))
                                                                          and m.group(1)[0].upper() in "PX" else "")] = m.group(2).strip()
    rows, worst = [], "PASS"
    rank = {"PASS": 0, "CHECK": 1, "FAIL": 2, "?": 1}
    for bno, vals in boards.items():
        shift = input_shift(data, vals)
        for cid, txt in vals.items():
            kind, item = by.get(cid, (None, None))
            if kind is None:
                rows.append((bno, cid, txt, "?", "no such check on this sheet"))
                continue
            unit = "ohm" if kind in ("P", "Pb", "X", "Xb") else "v"
            val = parse_value(txt, unit)
            if val is None:
                rows.append((bno, cid, txt, "?", "value not read"))
                continue
            if kind == "P":
                v, why = verdict_r(item, val)
            elif kind in ("Pb", "Xb"):
                v, why = ("PASS", "") if val > 20e6 else ("FAIL", "a bare board must read open: copper fault")
            elif kind == "X":
                v, why = ("FAIL", "supplies joined") if val < 100 else ("PASS", "")
            elif kind == "D":
                v, why = ("FAIL", "under 0.15 V: short") if val < 0.15 else ("PASS", "")
            elif kind == "I":
                lo, hi = item["range"]
                val = val / 1000 if re.search(r"(?i)ma$", txt.strip()) is None and val > 5 else val
                v, why = ("PASS", "") if lo <= val <= hi else (("FAIL", "at or over the expected idle")
                                                                if val > hi else ("CHECK", "lower than expected"))
            else:
                lo, hi = item["range"]
                if item["kind"] == "off":
                    v, why = ("PASS", "") if val < 0.3 else ("FAIL", "should be off")
                elif item["kind"] == "note":
                    v, why = "CHECK", str(item["note"])
                else:
                    d, vin = shift.get(cid, (0.0, None))
                    lo, hi = lo + d, hi + d
                    v, why = ("PASS", "") if lo <= val <= hi else ("FAIL", f"outside {lo:g} to {hi:g} V")
                    if vin is not None and d:
                        why = (why + "; " if why else "") + f"range moved {d:+.2f} V to follow the measured input ({vin:g} V)"
            rows.append((bno, cid, txt, v, why))
            worst = max(worst, v, key=lambda s: rank[s])
    # two boards: same point within 20 %
    if len(boards) >= 2:
        keys = sorted(boards)
        for cid in sorted(set.intersection(*[set(boards[k]) for k in keys]), key=natural):
            if not cid.startswith("P") or cid.endswith("b"):
                continue
            vals = [parse_value(boards[k][cid]) for k in keys]
            if any(v is None for v in vals):
                continue
            if all(math.isinf(v) for v in vals):
                continue
            fin = [v for v in vals if not math.isinf(v)]
            if len(fin) != len(vals) or max(fin) > 1.2 * min(fin) + 2:
                rows.append(("all", cid, " / ".join(boards[k][cid] for k in keys), "CHECK",
                             "boards differ by more than 20 %: the lower one has an extra load or a fault"))
                worst = max(worst, "CHECK", key=lambda s: rank[s])
    L = [f"# {data['board']} readings: {worst}", "", "| Board | Check | Reading | Result | Why |", "|---|---|---|---|---|"]
    for r in rows:
        L.append("| " + " | ".join(str(x) for x in r) + " |")
    text = "\n".join(L) + "\n"
    print(text)
    # the dated sheet the board's hardware test record points at (hw_tests.py score; pcb.py arrival score runs it)
    sheet = os.path.join(out, "scores", f"{datetime.date.today().isoformat()}_{os.path.splitext(os.path.basename(readings))[0]}.md")
    os.makedirs(os.path.dirname(sheet), exist_ok=True)
    with open(sheet, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n## Readings as reported\n\n```\n" + open(readings, encoding="utf-8", errors="replace").read().rstrip()
                + "\n```\n")
    print(f"score sheet: {sheet}")
    return worst, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("board_dir")
    ap.add_argument("cmd", nargs="?", default="build")
    ap.add_argument("readings", nargs="?")
    ap.add_argument("--pcb")
    ap.add_argument("--config")
    ap.add_argument("--out")
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    if a.cmd == "score":
        worst, _ = score(a.board_dir, a.readings, a.out)
        sys.exit(0 if worst == "PASS" else 1)
    data = build(a.board_dir, a.pcb, a.config, a.out, render=not a.no_render)
    print(f"{data['board']}: {len(data['probes'])} probe points, {len(data['pairs'])} supply pairs, "
          f"{len(data['vchecks'])} voltage checks, {len(data['polarity'])} polarised parts, "
          f"{len(data['bridge_spots'])} bridge spots shown of {data['bridge_spots_total']}, "
          f"{len(data['windows'])} photo windows")
    for p in data["problems"]:
        print("PROBLEM:", p)
    sys.exit(1 if data["problems"] else 0)


if __name__ == "__main__":
    main()
