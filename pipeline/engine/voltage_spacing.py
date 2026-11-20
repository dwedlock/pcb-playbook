"""Voltage spacing check (the owner 2026-11-03, cs_probe gate B): copper of a net that can sit at more than 15 V must keep
the IPC-2221B Table 6-1 spacing for the voltage across each gap, on every layer, with a margin for hot-plugged chargers.

    PCB_PROJECT=<board> python run.py voltage_spacing <board.kicad_pcb>       (KiCad's python; writes voltage_spacing.json
                                                                               and .txt to the board's gateB/, or VSPACE_OUT)

Voltages. board.py NET_VOLTAGE: {fnmatch pattern on the bare net name: (volts, reason)}, first match wins; every other
net counts as 5 V. Worst case means the highest the net reaches in use, hot-plug ringing included: a hot-plugged 20 V
USB-C source (a laptop charger arcs on contact) with a TVS on the input counts at that TVS's clamp voltage, without a
TVS at 1.5 x the nominal. The voltage across a gap is the larger of the two nets' (either can sit at 0 V in a fault),
except between nets of one VSPACE_GROUPS entry [(patterns, max volts between them, reason)]: a gate drive and the FET
it drives, a bootstrap and its switch node. The smallest matching group wins.

Spacing (mm), the hobbyist default (an assembled board that may never be conformal coated):
  outer copper under solder mask (tracks, pours)   B4 (external conductors with a permanent polymer coating: the
                                                   mask); VSPACE_MASK=0 (a bare board) uses B2
  an exposed pad or via on an outer layer           A6 (external component leads and terminations, uncoated): a gap
                                                   with a pad at either end, or an untented via (vias count as
                                                   masked copper when the board tents them on both sides)
  inner layers                                      B1 (internal conductors)
  Optional hobbyist margin (board.py VSPACE_AMPS_BAND = True, or env VSPACE_AMPS_BAND=1; off by default): a gap with
  a net carrying VSPACE_AMPS_STEP (2 A) or more takes the next voltage band, against dirt, damp and solder splashes
  beside a source that can feed an arc. Below about 300 V clean air does not break down across any gap (Paschen), so
  hot-plug damage comes from overvoltage on parts (cable ringing, VBUS onto CC / SBU), which this check does not see. Amps come from board.py VSPACE_AMPS (net ->
  amps) or power_paths.PATHS. VSPACE_MARGIN_STEPS (default 0) adds further bands to every gap.
Exempt: pad to pad inside one footprint, and any gap at a part whose own pads of the same two nets sit closer (the
part's pin pitch sets the gap there: route_out from its pins can do no better). board.py VSPACE_ACCEPT =
[(net, other net, reason)] for pairs the owner accepted.

How: a scratch copy of the board (every DRC check off but clearance) gets one KiCad custom rule per high-voltage net,
outer and inner, at the largest gap that net can need; kicad-cli's DRC measures every gap (tracks, pads, vias, zone
fills) and each hit is then judged against the gap its two nets need. kicad-cli stops at about 500 clearance hits, so
the nets run in groups, split until no group is capped. VSPACE_REFILL=1 also refills the pours with the rules first,
which shows what is left once the pours keep the spacing (the zone hits are the pours' clearance, fixed by putting
the rules in the board's .kicad_dru). Exit 1 when any gap is short."""
import fnmatch
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

import board_cfg as BC
import canon
import netnames as NN
import toolpaths

# IPC-2221B Table 6-1: (band top volts, B1 internal, B2 external bare uncoated, B4 external with permanent polymer
# coating (solder mask), A6 external component leads and terminations uncoated)
IPC = [(15, 0.05, 0.10, 0.05, 0.13), (30, 0.05, 0.10, 0.05, 0.25), (50, 0.10, 0.60, 0.13, 0.40),
       (100, 0.10, 0.60, 0.13, 0.50), (150, 0.20, 0.60, 0.40, 0.80), (170, 0.20, 1.25, 0.40, 0.80),
       (250, 0.20, 1.25, 0.40, 0.80), (300, 0.20, 1.25, 0.40, 0.80), (500, 0.25, 2.50, 0.80, 1.50)]
KINDS = ("outer", "pad", "inner")         # masked outer copper, an exposed pad or via at either end, inner layers
_TENT = {}


def vias_tented(pcb):
    """True when the board setup tents vias on both sides ((tenting (front yes) (back yes)), KiCad's default): a
    tented via is copper under solder mask, so its gaps to tracks, pours and other vias are B4, not A6 (cs_obd
    review 2026-11-03). Per-via tenting overrides are not read."""
    if pcb not in _TENT:
        try:
            txt = open(pcb, encoding="utf-8").read(200000)
            m = re.search(r"\(tenting\s*\(front (yes|no)\)\s*\(back (yes|no)\)", txt)
            _TENT[pcb] = bool(m and m.group(1) == "yes" and m.group(2) == "yes")
        except OSError:
            _TENT[pcb] = False
    return _TENT[pcb]


def exposed(tented):
    """The DRC condition for 'an exposed item at either end': pads, and vias unless tented."""
    return "(A.Type == 'Pad' || B.Type == 'Pad')" if tented else \
        "(A.Type == 'Pad' || B.Type == 'Pad' || A.Type == 'Via' || B.Type == 'Via')"
DEFAULT_V = 5.0
CAP = 450                                  # clearance hits at which a DRC run counts as capped (kicad-cli stops ~500)


def band(volts, steps=0):
    i = next((k for k, row in enumerate(IPC) if volts <= row[0]), len(IPC) - 1)
    return min(i + steps, len(IPC) - 1)


def gaps(volts, steps=0):
    """{kind: mm} (KINDS) for `volts` moved up `steps` bands; 15 V or less needs nothing beyond the fab's rules."""
    if volts <= 15 and not steps:
        return dict(outer=0.0, pad=0.0, inner=0.0)
    _top, b1, b2, b4, a6 = IPC[band(volts, steps)]
    outer = b4 if os.environ.get("VSPACE_MASK", "1") != "0" else b2
    return dict(outer=outer, pad=max(outer, a6), inner=b1)


_NV = {}


def net_volts(name):
    """(volts, why) for a net from board.py NET_VOLTAGE (first matching pattern), else DEFAULT_V. Cached: the power
    tools ask for every clearance they test (cs_probe's power_fanout spent over an hour in fnmatch before this)."""
    if name in _NV:
        return _NV[name]
    _NV[name] = _net_volts(name)
    return _NV[name]


def _net_volts(name):
    for pat, val in (BC.get("NET_VOLTAGE", {}) or {}).items():
        if fnmatch.fnmatchcase(name, pat):
            return (val[0], val[1]) if isinstance(val, (tuple, list)) else (float(val), "")
    return DEFAULT_V, "default"


def path_amps():
    amps = dict(BC.get("VSPACE_AMPS", {}) or {})
    if amps:
        return amps
    try:
        import power_paths
        for p in power_paths.PATHS:
            a = sum(s[2] for s in p["sinks"])
            amps[NN.bare(p["net"])] = max(amps.get(NN.bare(p["net"]), 0.0), a)
    except Exception:
        pass
    return amps


def out_dir_of(pcb):
    """VSPACE_OUT, else the board's gateB/ folder (gate B's record reads it there), else beside the board."""
    prj = os.environ.get("PCB_PROJECT", "")
    d = os.environ.get("VSPACE_OUT") or (os.path.join(prj, "gateB") if prj and os.path.isdir(os.path.join(prj, "gateB"))
                                          else os.path.dirname(os.path.abspath(pcb)))
    return d


class Need:
    def __init__(self):
        self.amps = path_amps()
        self.step_a = float(BC.get("VSPACE_AMPS_STEP", 2.0))
        env = os.environ.get("VSPACE_AMPS_BAND")
        self.amp_band = (env != "0") if env is not None else bool(BC.get("VSPACE_AMPS_BAND", False))
        self.margin = int(os.environ.get("VSPACE_MARGIN_STEPS", BC.get("VSPACE_MARGIN_STEPS", 0)))
        self.groups = BC.get("VSPACE_GROUPS", []) or []
        self._memo = {}

    def high(self, n):
        return self.amp_band and self.amps.get(n, 0.0) >= self.step_a

    def volts(self, a, b):
        v = max(net_volts(a)[0], net_volts(b)[0] if b else DEFAULT_V)
        for pats, gv, _why in self.groups:
            if b and any(fnmatch.fnmatchcase(a, p) for p in pats) and any(fnmatch.fnmatchcase(b, p) for p in pats):
                v = min(v, gv)
        return v

    def pair(self, a, b, kind):
        """mm the gap between nets a and b needs, kind in KINDS. The amps band counts only a net above
        15 V: a 2 A ground return or 5 V rail cannot feed an arc from the other net's low-current 28 V. A no-connect
        pin (unconnected-*) has no source of its own: the class clearance applies."""
        key = (a, b, kind)
        if key not in self._memo:
            self._memo[key] = self._pair(a, b, kind)
        return self._memo[key]

    def _pair(self, a, b, kind):
        if any(n and n.startswith("unconnected-") for n in (a, b)):
            return 0.0
        hot = [n for n in (a, b) if n and net_volts(n)[0] > 15]
        steps = self.margin + (1 if any(self.high(n) for n in hot) else 0)
        return gaps(self.volts(a, b), steps)[kind]

    def most(self, n):
        """{kind: mm}, the largest gap net n can need against any net (a 2 A partner bumps it too): its DRC rules."""
        steps = self.margin + (1 if self.amp_band else 0)
        return gaps(net_volts(n)[0], steps)


def net_cond(raw_name):
    rn = raw_name.replace("'", "")
    return f"(A.NetName == '{rn}' && B.NetName != '{rn}') || (B.NetName == '{rn}' && A.NetName != '{rn}')"


def rule_lines(name, cond, g, keep_zero=False, tented=False, tag=""):
    """[(mm, rule text)] for one condition: masked outer copper, then an exposed pad or via (after it, so it wins),
    then inner layers. Rule names read 'VS <net or group> <kind> <mm>[ <tag>]' (judge() parses them)."""
    out = []
    for kind, lay, extra in (("outer", "outer", ""), ("pad", "outer", f" && {exposed(tented)}"), ("inner", "inner", "")):
        mm = max(g[kind], 0.0)
        if mm > 0 or keep_zero:
            out.append((mm, f"(rule \"{name} {kind} {mm:.2f}{' ' + tag if tag else ''}\" (layer {lay}) (condition \"({cond}){extra}\") "
                            f"(constraint clearance (min {mm:.3f}mm)))"))
    return out


MARK = "# voltage spacing (voltage_spacing.py, board.py NET_VOLTAGE): do not hand-edit"


class Classes:
    """The net classes of a .kicad_pro and the cross-class rules of the .kicad_dru beside it: the clearances a VS rule
    must never go under. KiCad's last matching custom rule replaces the net class clearance (and every earlier custom
    rule), even when it is smaller (tested 2026-11-03: a 0.05 mm custom rule hid a 0.3 mm class violation), so each VS
    rule is written per other net class at no less than both classes and any cross-class rule (cs_rad review)."""

    def __init__(self, pro_path, dru_path=None):
        try:
            pro = json.load(open(pro_path, encoding="utf-8"))
        except (OSError, ValueError):
            pro = {}
        ns = pro.get("net_settings", {})
        self.clr = {c["name"]: float(c.get("clearance", 0.0) or 0.0) for c in ns.get("classes", [])}
        self.clr.setdefault("Default", 0.0)
        self.pats = [(NN.bare(p["pattern"]), p["netclass"]) for p in ns.get("netclass_patterns", [])]
        mins = pro.get("board", {}).get("design_settings", {}).get("rules", {})
        self.board_min = float(mins.get("min_clearance", 0.0) or 0.0)
        self.cross = []
        if dru_path and os.path.exists(dru_path):
            for line in open(dru_path, encoding="utf-8"):
                if line.lstrip().startswith("#") or MARK in line:
                    continue
                m = re.search(r'\(condition "([^"]*)"\)\s*\(constraint clearance \(min ([\d.]+)mm\)\)', line)
                if m and "memberOfFootprint" not in m.group(1) and "VS " not in line:
                    ca = re.search(r"A\.NetClass\s*==\s*'([^']+)'", m.group(1))
                    cb = re.search(r"B\.NetClass\s*!=\s*'([^']+)'", m.group(1))
                    if ca and cb and ca.group(1) == cb.group(1):
                        self.cross.append((ca.group(1), float(m.group(2))))
        self._of = {}

    def of(self, n):
        """The class of bare net n: the first matching pattern, else Default."""
        if n not in self._of:
            self._of[n] = next((c for p, c in self.pats if fnmatch.fnmatchcase(n, p)), "Default")
        return self._of[n]

    def floor(self, ca, cb):
        """The clearance KiCad would keep between classes ca and cb without the VS block."""
        f = max(self.clr.get(ca, 0.0), self.clr.get(cb, 0.0), self.board_min)
        for cls, v in self.cross:
            if (ca == cls) != (cb == cls):
                f = max(f, v)
        return f

    def floor_nets(self, a, b):
        return self.floor(self.of(a), self.of(b))


def dru_block(net_names, classes=None, tented=False, part_rules=()):
    """The design rules that keep the gaps. For each net above 15 V and each other net class: its gap against the nets
    of that class (outer, exposed pad or via, inner; its own 2 A band), written only where the gap is wider than what the
    net classes and cross-class rules already keep, and never under it; smallest first. Then one rule set per
    VSPACE_GROUPS group (nets that move together), then `part_rules` (a part's own pin gap), so KiCad's last matching
    rule gives each pair its gap. approvals.install_rules appends the block to the gate A rules, so the pours (pcbnew and
    kicad-cli fills read the .kicad_dru), gate B's DRC and routing's DRC all keep the gaps. `net_names` = {bare name:
    name as KiCad spells it}. '' when board.py declares no NET_VOLTAGE."""
    if not BC.get("NET_VOLTAGE"):
        return ""
    # by name, so the rules come out in one order run after run (the names arrive from a set: cs_probe's .kicad_dru
    # changed in 133 lines between gate B and the route, the same rules reordered)
    net_names = dict(sorted(net_names.items()))
    need = Need()
    classes = classes or Classes("")
    rows = []
    for n, rn in net_names.items():
        v = net_volts(n)[0]
        if n == "GND" or n.startswith("unconnected-") or v <= 15:
            continue
        g = gaps(v, need.margin + (1 if need.high(n) else 0))
        r = rn.replace("'", "")
        for cls in sorted(classes.clr):
            fl = classes.floor(classes.of(n), cls)
            gc = {k: (mm if mm > fl + 1e-9 else 0.0) for k, mm in g.items()}
            if not any(gc.values()):
                continue
            # a no-connect pin has no source of its own (Need.pair gives 0): KiCad's == and != take wildcards
            cond = (f"(A.NetName == '{r}' && B.NetName != '{r}' && B.NetName != 'unconnected-*' && B.NetClass == '{cls}')"
                    f" || (B.NetName == '{r}' && A.NetName != '{r}' && A.NetName != 'unconnected-*' && A.NetClass == '{cls}')")
            rows += rule_lines(f"VS {n}", cond, gc, tented=tented, tag=cls)
    out = [MARK] + [r for _g, r in sorted(rows, key=lambda r: r[0]) if _g > 0]
    # VSPACE_GROUPS: nets that move together. Need.volts caps a pair at the smallest group both nets are in, so the
    # groups go largest cap first (KiCad's last matching rule wins), one rule set per hot member against the others,
    # at the member's own volts capped by the group (a group never widens a gap, and never touches two cool members)
    for k, (pats, gv, why) in sorted(enumerate(need.groups), key=lambda e: -e[1][1]):
        names = [n for n in net_names if any(fnmatch.fnmatchcase(n, p) for p in pats)]
        hot = [n for n in names if net_volts(n)[0] > 15]
        if len(names) < 2 or not hot:
            continue
        out.append(f"# group {k + 1}: {why}")
        for h in sorted(hot):
            rest = [n for n in names if n != h]
            g = gaps(min(gv, net_volts(h)[0]), need.margin + (1 if need.high(h) else 0))
            # a group's rule replaces the class clearance for its pairs: never below any pair's floor
            fl = max([classes.floor_nets(h, m) for m in rest] + [0.0])
            g = {kd: max(v, fl) for kd, v in g.items()}
            rh = net_names[h].replace("'", "")
            inset = lambda side: "(" + " || ".join(f"{side}.NetName == '{net_names[m].replace(chr(39), '')}'"
                                                   for m in rest) + ")"
            cond = f"(A.NetName == '{rh}' && {inset('B')}) || (B.NetName == '{rh}' && {inset('A')})"
            out += [r for _g, r in rule_lines(f"VS group {k + 1}", cond, g, keep_zero=True, tented=tented, tag=h)]
    out += list(part_rules)
    return "\n".join(out) + "\n"


def part_rules(pcb, net_names, classes):
    """DRC rules for the exemption judge() and power_patch.vs_part_gap already make: at a part whose own pins of two
    nets sit closer than the gap those nets need (a USB-C receptacle's VBUS beside GND, 0.2 mm; a WSON pin beside its
    exposed pad), copper touching that part keeps the pin gap (never under the class floor) between those two nets.
    Without them DRC failed the connector's own pads and every track ending in them (cs_rad 2026-11-03: 13 errors at
    J1 and U10; the cs_rad thread's patch). Last in the block, so these pairs get the pin gap. [] without pcbnew."""
    try:
        from kio import load_board
    except ImportError:
        return []
    if not BC.get("NET_VOLTAGE"):
        return []
    need = Need()
    out = []
    # a part the gate A rules already relax ('pin neck <ref>', 'pads inside <ref>': its own pin gap, under the class
    # clearance) takes that floor, not the classes' (cs_satpower U1: TI's land leaves 0.2 mm between VBAT_IN and
    # IN_GATE, HighCurrent's 0.25 floor failed the part's own pads)
    relax = {}
    try:
        for line in open(os.path.splitext(pcb)[0] + ".kicad_dru", encoding="utf-8"):
            m = re.match(r'\(rule "(?:pin neck|pads inside) (\S+)".*\(constraint clearance \(min ([\d.]+)mm\)\)', line)
            if m:
                relax[m.group(1)] = min(relax.get(m.group(1), 9.0), float(m.group(2)))
    except OSError:
        pass
    for ref, (_nets, g, _box) in sorted(part_gaps(load_board(pcb)).items()):
        for (na, nb), d in sorted(g.items()):
            if na.startswith("unconnected-") or nb.startswith("unconnected-"):
                continue
            fl = classes.floor_nets(na, nb)
            fl = min(fl, relax[ref]) if ref in relax else fl
            mm = max(math.floor(d * 1000 + 1e-6) / 1000, fl)
            if need.pair(na, nb, "pad") <= mm + 1e-6:
                continue
            ra, rb = (net_names.get(n, n).replace("'", "") for n in (na, nb))
            out.append(f"(rule \"VS part {ref} {na}/{nb} {mm:.3f}\" (layer outer) (condition \"(A.memberOfFootprint('{ref}') "
                       f"|| B.memberOfFootprint('{ref}')) && ((A.NetName == '{ra}' && B.NetName == '{rb}') || "
                       f"(A.NetName == '{rb}' && B.NetName == '{ra}'))\") (constraint clearance (min {mm:.3f}mm)))")
    return (["# a part's own pin gap (judge() exempts it; power_patch.vs_part_gap keeps it)"] + out) if out else []


def board_nets(pcb):
    """{bare name: KiCad name} read from the board file's text (no pcbnew needed)."""
    txt = open(pcb, encoding="utf-8").read()
    names = set(re.findall(r'\(net "([^"]*)"\)', txt)) | set(re.findall(r'\(net \d+ "([^"]*)"\)', txt))
    return {NN.bare(n): n for n in sorted(names) if NN.bare(n)}


def install(pcb):
    """Append (or refresh) the voltage spacing block in the .kicad_dru beside `pcb`. Returns a line saying so, or ''."""
    dru = os.path.splitext(pcb)[0] + ".kicad_dru"
    nets = board_nets(pcb)
    classes = Classes(os.path.splitext(pcb)[0] + ".kicad_pro", dru)
    block = dru_block(nets, classes, vias_tented(pcb), part_rules(pcb, nets, classes))
    if not block or not os.path.exists(dru):
        return ""
    txt = open(dru, encoding="utf-8").read()
    open(dru, "w", encoding="utf-8", newline="\n").write(with_block(txt, block))
    return f"voltage spacing rules: {block.count('(rule ')} (nets above 15 V, board.py NET_VOLTAGE)"


def with_block(dru_text, block):
    """dru_text with any earlier voltage spacing block replaced by `block` (appended last: the last rule wins)."""
    keep = dru_text.split("\n" + MARK)[0].rstrip() if MARK in dru_text else dru_text.rstrip()
    return keep + "\n" + block if block else keep + "\n"


_NEED = []


def need():
    """One Need for the process (power_paths read once)."""
    if not _NEED:
        _NEED.append(Need())
    return _NEED[0]


PIN_FIELD = 0.5      # mm round a part's box where its escapes still run at its own pin pitch


def part_gaps(b):
    """{ref: (set of nets, {(net a, net b): closest pad edge gap mm})} from pad boxes: the part's own pin spacing."""
    import pcbnew
    out = {}
    for fp in b.GetFootprints():
        pads = [(NN.bare(p.GetNetname()), p.GetBoundingBox()) for p in fp.Pads() if NN.bare(p.GetNetname())]
        g = {}
        for i in range(len(pads)):
            for k in range(i + 1, len(pads)):
                na, ba = pads[i]
                nb, bb = pads[k]
                if na == nb:
                    continue
                dx = max(0, max(ba.GetLeft(), bb.GetLeft()) - min(ba.GetRight(), bb.GetRight()))
                dy = max(0, max(ba.GetTop(), bb.GetTop()) - min(ba.GetBottom(), bb.GetBottom()))
                d = pcbnew.ToMM(int((dx * dx + dy * dy) ** 0.5))
                key = tuple(sorted((na, nb)))
                g[key] = min(g.get(key, 99.0), d)
        if g:
            box = fp.GetBoundingBox(False, False)
            box.Inflate(pcbnew.FromMM(PIN_FIELD))
            out[fp.GetReference()] = ({n for n, _b in pads}, g, box)
    return out


def scratch(pcb, tmp):
    base = os.path.join(tmp, "vs")
    shutil.copyfile(pcb, base + ".kicad_pcb")
    src = os.path.splitext(pcb)[0]
    pro = json.load(open(src + ".kicad_pro", encoding="utf-8")) if os.path.exists(src + ".kicad_pro") else {}
    sev = pro.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rule_severities", {})
    for k in list(sev):
        sev[k] = "error" if k == "clearance" else "ignore"
    for k in ("unconnected_items", "silk_overlap", "silk_over_copper", "lib_footprint_issues", "lib_footprint_mismatch",
              "track_dangling", "via_dangling", "footprint_symbol_mismatch", "text_height", "text_thickness"):
        sev[k] = "ignore"
    json.dump(pro, open(base + ".kicad_pro", "w", encoding="utf-8"), indent=1)
    rules = open(src + ".kicad_dru", encoding="utf-8").read() if os.path.exists(src + ".kicad_dru") else "(version 1)\n"
    return base, rules


def run_group(base, rules, group, raw, need, refill, tented=False):
    rows = []
    for n in group:
        rows += rule_lines(f"VS {n}", net_cond(raw.get(n, n)), need.most(n), tented=tented)
    lines = [r for _g, r in sorted(rows, key=lambda r: r[0])]
    open(base + ".kicad_dru", "w", encoding="utf-8").write(rules.rstrip() + "\n" + "\n".join(lines) + "\n")
    rep = base + ".drc.json"
    cmd = [toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-error", "-o", rep]
    subprocess.run(cmd + (["--refill-zones"] if refill else []) + [base + ".kicad_pcb"], capture_output=True, text=True)
    vs = [v for v in json.load(open(rep, encoding="utf-8")).get("violations", []) if v.get("type") == "clearance"]
    return vs


def measure(base, rules, nets, raw, need, refill, log, tented=False):
    """every clearance hit of the high-voltage nets, run in groups small enough that kicad-cli lists them all."""
    todo, hits = [list(nets)], []
    while todo:
        g = todo.pop()
        vs = run_group(base, rules, g, raw, need, refill, tented)
        if len(vs) >= CAP and len(g) > 1:
            todo += [g[:len(g) // 2], g[len(g) // 2:]]
            continue
        log.append(f"  DRC group of {len(g)} net(s): {len(vs)} clearance hit(s){' (capped)' if len(vs) >= CAP else ''}")
        hits += vs
    return hits


def judge(hits, need, parts, accept, tented=False):
    short, exempt, accepted, seen = [], [], [], set()
    for v in hits:
        m = re.search(r"rule 'VS (\S+) (outer|pad|inner) ([0-9.]+)'.*?actual ([0-9.]+) mm", v.get("description", ""))
        if not m:
            continue
        its = v.get("items", [])
        descs = [i.get("description", "") for i in its]
        nets = [NN.bare(x.group(1)) if (x := re.search(r"\[([^\]]*)\]", d)) else "" for d in descs]
        net, kind, actual = m.group(1), m.group(2), float(m.group(4))
        if kind != "inner":            # which outer gap: an exposed pad or via at either end, or masked copper
            kind = "pad" if any(d.startswith(("Pad",) if tented else ("Pad", "Via")) for d in descs) else "outer"
        other = next((x for x in nets if x != net), "")
        key = (tuple(sorted(descs)), round(actual, 3))
        if key in seen:                      # both nets of a pair are high voltage: one hit per rule
            continue
        seen.add(key)
        need_mm = need.pair(net, other, kind)
        if actual >= need_mm - 0.001:
            continue
        lay = re.search(r" on ([^\s,]+)", descs[0])
        pos = its[0]["pos"] if its else None
        row = dict(net=net, other=other, layer_kind=kind, need_mm=need_mm, actual_mm=actual,
                   volts=need.volts(net, other), layer=lay.group(1) if lay else "",
                   items=[d[:80] for d in descs], kicad_xy=[pos["x"], pos["y"]] if pos else None,
                   kind="zone" if any(d.startswith("Zone") for d in descs) else "copper")
        fps = [x.group(1) if (x := re.search(r"Pad \S+ \[[^\]]*\] of (\S+)", d)) else None for d in descs]
        why = None
        if len(fps) == 2 and fps[0] and fps[0] == fps[1]:
            why = f"pads of {fps[0]}"
        else:
            pk = tuple(sorted((net, other)))
            for ref, (fnets, g, box) in parts.items():
                if pk not in g or actual < g[pk] - 0.001:
                    continue
                import pcbnew
                if ref in fps or (pos and box.Contains(pcbnew.VECTOR2I(pcbnew.FromMM(pos["x"]), pcbnew.FromMM(pos["y"])))):
                    why = f"at {ref}'s own pin gap {g[pk]:.2f} mm"
                    break
        if why:
            row["exempt"] = why
            exempt.append(row)
        elif (net, other) in accept or (other, net) in accept:
            row["accepted"] = accept.get((net, other)) or accept.get((other, net))
            accepted.append(row)
        else:
            short.append(row)
    return short, exempt, accepted


def main(pcb):
    import pcbnew
    b = pcbnew.LoadBoard(pcb)
    raw = {NN.bare(str(n)): str(n) for n in b.GetNetsByName().keys() if NN.bare(str(n))}
    need = Need()
    if BC.get("NET_VOLTAGE") is None:
        print("voltage spacing: board.py has no NET_VOLTAGE. Declare every net that can exceed 15 V (USB-C PD inputs, "
              "gate drives, bootstraps, meter inputs); NET_VOLTAGE = {} says none does")
        json.dump(dict(board=os.path.basename(pcb), approval_sha256=canon.approval_hash(pcb), ok=False, declared=False),
                  open(os.path.join(out_dir_of(pcb),
                                    "voltage_spacing.json"), "w"), indent=1)
        return 1
    hv = [n for n in sorted(raw) if n != "GND" and not n.startswith("unconnected-") and net_volts(n)[0] > 15]
    refill = os.environ.get("VSPACE_REFILL") == "1"
    out_dir = out_dir_of(pcb)
    tmp = tempfile.mkdtemp(prefix="vspace_")
    base, rules = scratch(pcb, tmp)
    log = []
    tag = "_refill" if refill else ""
    cache = os.path.join(out_dir, f"voltage_spacing{tag}_hits.json")
    if os.environ.get("VSPACE_REJUDGE") and os.path.exists(cache):      # re-judge the last run's DRC hits (rule changes)
        hits, log = json.load(open(cache, encoding="utf-8")), ["  DRC hits re-read from " + os.path.basename(cache)]
    else:
        hits = measure(base, rules, hv, raw, need, refill, log, vias_tented(pcb))
        json.dump(hits, open(cache, "w", encoding="utf-8"))
    accept = {(a, c): r for a, c, r in BC.get("VSPACE_ACCEPT", [])}
    short, exempt, accepted = judge(hits, need, part_gaps(b), accept, vias_tented(pcb))
    eb = b.GetBoardEdgesBoundingBox()           # board frame: mm from the outline's left and bottom edges, y up
    x0, y0 = pcbnew.ToMM(eb.GetLeft()), pcbnew.ToMM(eb.GetBottom())
    for r in short + exempt + accepted:
        if r["kicad_xy"]:
            r["at"] = [round(r["kicad_xy"][0] - x0, 2), round(y0 - r["kicad_xy"][1], 2)]
    nets = []
    for n in hv:
        v, why = net_volts(n)
        g = gaps(v, need.margin + (1 if need.high(n) else 0))
        nets.append(dict(net=n, volts=v, why=why, amps=need.amps.get(n, 0.0), outer_mm=g["outer"], pad_mm=g["pad"],
                         inner_mm=g["inner"]))
    res = dict(board=os.path.basename(pcb), approval_sha256=canon.approval_hash(pcb), ok=not short,
               mask=os.environ.get("VSPACE_MASK", "1") != "0", vias_tented=vias_tented(pcb),
               declared=BC.get("NET_VOLTAGE") is not None, refilled=refill, amps_band=need.amp_band, margin_steps=need.margin,
               nets=nets, short=short, exempt=exempt, accepted=accepted)
    json.dump(res, open(os.path.join(out_dir, f"voltage_spacing{tag}.json"), "w"), indent=1)
    nz = sum(r["kind"] == "zone" for r in short)
    txt = [f"VOLTAGE SPACING {os.path.basename(pcb)}{' (pours refilled with the rules)' if refill else ''}: "
           f"{len(hv)} nets above 15 V; {len(short)} short gap(s) ({nz} to a pour, {len(short) - nz} copper to copper), "
           f"{len(exempt)} at a part's own pin gap (exempt), {len(accepted)} accepted"]
    txt += log
    for d in nets:
        txt.append(f"  {d['net']:14} {d['volts']:6.1f} V {d['amps']:4.1f} A  pad/via {d['pad_mm']:.2f} mm, masked "
                   f"{d['outer_mm']:.2f} mm, inner {d['inner_mm']:.2f} mm (against GND)  {d['why']}")
    by = {}
    for r in short:
        by.setdefault((r["net"], r["other"], r["layer"]), []).append(r)
    for (n, o, l), rs in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        w = min(rs, key=lambda r: r["actual_mm"])
        txt.append(f"  SHORT {n} - {o or '?'} on {l}: {len(rs)} spot(s) ({rs[0]['kind']}), closest {w['actual_mm']:.3f} "
                   f"of {w['need_mm']:.2f} mm ({w['volts']:.0f} V) at {w.get('at')}")
    open(os.path.join(out_dir, f"voltage_spacing{tag}.txt"), "w").write("\n".join(txt) + "\n")
    print("\n".join(txt[:80]))
    shutil.rmtree(tmp, ignore_errors=True)
    return 1 if short else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
