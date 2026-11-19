"""Layer-use gate for 6-layer boards (docs/08-staged-layout.md, "Default 6-layer stack"): which copper may go on which layer.

    python check_layer_rules.py <board.kicad_pcb> [--stack new|old] [--allow FILE] [--quiet]
                                [--power-nets FILE|REGEX | --power-nets-file FILE | --power-regex REGEX]
                                [--power-classes REGEX]

Copper stack: F.Cu = L1, In1.Cu..In4.Cu = L2..L5, B.Cu = L6. The copper layers are read from the board's layer table by type
(signal, power, mixed, jumper), so renamed layers (KiCad 5 user names, or a user name such as L3_Signal_Power used in an item)
map to their place in the stack. Rules per stack:

    new (default for new boards, 2026-10-09)        old (mother_hat rev A)
    L1  signal + parts, overflow power OK           L1  signal + parts, power OK
    L2  solid GND: only GND copper                  L2  solid GND: only GND copper
    L3  signal: no supply-rail copper               L3  signal + power trunks
    L4  signal: no supply-rail copper               L4  signal + power trunks
    L5  power planes: zones only, no tracks         L5  split power: zones only, no tracks
    L6  signal + parts, overflow power OK           L6  GND + heat pad: zones only, no tracks

Checked copper: tracks, arcs, zones (also zones inside footprints), board graphics on copper layers (gr_line, gr_arc, gr_circle,
gr_rect, gr_poly, gr_curve, gr_text) and footprint graphics on copper layers (fp_*). A violation is one such item:
  - a supply rail's copper on L3 or L4 (new stack only);
  - copper of any net other than ground on L2 (including copper with no net, such as a footprint's fp_poly);
  - anything but a zone on a plane layer (L5; L6 too in the old stack), unless the allow-list approves it.
Vias and pads are not checked (they pass through every layer; unused inner pads are a fab setting).
Ground copper on L3/L4 (stitching, small pours) is allowed. Pours are listed as notes, because a big pour there can still close
the orthogonal routing channels; the reviewer judges that at gate B.

Supply rails = nets in a power net class (class name matching --power-classes, default "power|current|pwr|supply"), PLUS nets
matching the name pattern. Classes are read the way KiCad assigns them: KiCad 6 class lists (net_settings.classes[].nets),
KiCad 7+ netclass_assignments (a name or a list) and netclass_patterns (anchored wildcard or anchored regex; every matching
pattern applies, so a net can carry several classes), and KiCad 5 (net_class ... (add_net ...)) blocks in the board.
The default name pattern (DEFAULT_SUPPLY below) is tested on the net's last path part (/sheet/+5V -> +5V), case-insensitive:
  names starting with + or -<digit>; names starting with a voltage (3V3, 1V8, 5V0_AUX, 12V, P3V3, 3.3V; not LED_DATA_3V3);
  a voltage after a short power prefix (PWR_5V, SYS_3V3); VBUS VSYS VBAT VIN VOUT VCC VDD VEE VIO VREG VMOT VPP VCORE VUSB VMAIN
  as a name part, with short prefixes and suffixes (AVDD, PVIN, IOVDD, VDD_IO, V_BAT); BAT and BAT+.
  A name that ends in a signal suffix (_SENSE _SNS _DET _MON _EN _OK _PG _ADC _FB ...) is a signal, not a rail (VBUS_DET).
--power-regex replaces that pattern with your regex; --power-nets-file replaces it with a file of net names or glob patterns
(one per line, # comments); --power-nets takes either (a file if it exists; a value that looks like a file path but does not
exist is an error, never a regex).
Ground (GND anywhere in the name, VSS..., 0V, EARTH, SHIELD, CHASSIS; but not GND_SENSE or BATT_GND_DET, which end in a signal
suffix) is never a supply rail, and is the only copper allowed on L2.

Allow-list (--allow, the gate B exceptions), one entry per line; a # at the line start or after a space starts the reason
(so a net named /CS# is read whole):
  <layer> <net>         approve the tracks/shapes of <net> on a plane layer (<layer>: L1..L6, the KiCad name, or *)
  <layer> uuid:<uuid>   approve one track or shape on a plane layer
  signal <net>          <net> is a signal, not a supply rail (a false positive of the name pattern), on every layer
  supply <net>          <net> is a supply rail the name pattern and the .kicad_pro classes miss (a class added after gate A
                        lives only in placement.NETCLASSES, because the project's classes are frozen with gate A)
An approval cannot put a real supply rail on L3/L4: the rule is "never". `signal` and `supply` only correct the
classification, and a `signal` reason is printed so the reviewer can check it.

Exit 0 = pass, 1 = violations, 2 = the board or an input cannot be read, is not 6 copper layers, or has copper on a layer that
is not in its layer table. Standard library only.
"""
import argparse
import fnmatch
import json
import math
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sexp   # noqa: E402
import netnames as NN   # noqa: E402

CU = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "In5.Cu", "In6.Cu", "B.Cu"]   # L-names in messages: 8-layer order
LNAME = {k: f"L{i + 1}" for i, k in enumerate(CU)}
COPPER_TYPES = {"signal", "power", "mixed", "jumper"}
CANON = re.compile(r"^(F|B|In\d+)\.Cu$")

# (layer -> role). "gnd": ground only. "sig": signals, no supply rails. "plane": zones only, tracks need an approval.
# "any": anything (outer layers that carry parts, or the old stack's power/signal layers).
STACKS = {
    "new": {"F.Cu": "any", "In1.Cu": "gnd", "In2.Cu": "sig", "In3.Cu": "sig", "In4.Cu": "plane", "B.Cu": "any"},
    # 8 layers (cs_core 2026-10-11): L1 any | L2 GND | L3 sig | L4 sig | L5 3V3_AO plane | L6 sig | L7 power islands | L8 any
    "new8": {"F.Cu": "any", "In1.Cu": "gnd", "In2.Cu": "sig", "In3.Cu": "sig", "In4.Cu": "plane", "In5.Cu": "sig",
             "In6.Cu": "plane", "B.Cu": "any"},
    # 8 layers as rule 9 plus two signal layers under L5 (cs_core list 22, cs_probe 2026-10-31): L1 any | L2 GND | L3 sig |
    # L4 sig | L5 power islands | L6 sig | L7 sig | L8 any
    "new8s": {"F.Cu": "any", "In1.Cu": "gnd", "In2.Cu": "sig", "In3.Cu": "sig", "In4.Cu": "plane", "In5.Cu": "sig",
              "In6.Cu": "sig", "B.Cu": "any"},
    "old": {"F.Cu": "any", "In1.Cu": "gnd", "In2.Cu": "any", "In3.Cu": "any", "In4.Cu": "plane", "B.Cu": "plane"},
    # 4 layers (cs_io, list 14): L1 any | L2 GND (VE_GND on the VE side) | L3 power and signals | L4 any
    "io4": {"F.Cu": "any", "In1.Cu": "gnd", "In2.Cu": "any", "B.Cu": "any"},
}

DEFAULT_SUPPLY = (r"^\+|^-\d"
                  r"|^P?\d+V\d*($|[_\-])|^P?\d+\.\d+V($|[_\-])"
                  r"|^(PWR|SYS|AUX|MAIN)_P?\d+(\.\d+)?V\d*($|[_\-])"
                  r"|(^|[_\-])(IO|[ADP])?V_?(BUS|SYS|BAT|IN|OUT|CC|DD|EE|IO|REG|MOT|PP|CORE|USB|MAIN)[A-Z0-9]{0,3}($|[_\-])"
                  r"|^BAT\+?$")
SIGNAL_SUFFIX = r"[_\-](SENSE|SNS|DET|DETECT|MON|EN|ENABLE|OK|PG|PGOOD|ADC|FB|INT|ALERT|STAT|CTRL)\d*$"
GROUND = r"GND|^VSS|^0V$|^EARTH|^SHIELD|^CHASSIS"
DEFAULT_CLASSES = r"power|current|pwr|supply"
LIST_EXT = re.compile(r"\.(txt|lst|list|csv|nets?)$", re.I)
SHAPES = ("line", "arc", "circle", "rect", "poly", "curve", "text")


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def leaf(net):
    return NN.bare(net)                  # the one net-name helper (list 6 item 16)


def is_ground(net):
    """Ground nets; a name with a signal suffix (GND_SENSE, BATT_GND_DET) is a signal, not ground."""
    n = leaf(net or "")
    return bool(n) and re.search(GROUND, n, re.I) is not None and re.search(SIGNAL_SUFFIX, n, re.I) is None


def strip_comment(line):
    """(text, reason): a comment starts at a '#' at the line start or after white space, so '/CS#' stays a net name."""
    m = re.search(r"(^|\s)#", line)
    return (line[:m.start()].strip(), line[m.end():].strip()) if m else (line.strip(), "")


def poly_area(pts):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))) / 2 if pts else 0.0


def bbox(pts):
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)) if pts else None


class Board:
    """The copper items of a .kicad_pcb (KiCad 5-10 syntax), each with its canonical layer name and net name."""

    def __init__(self, path):
        self.path = path
        self.tree = sexp.parse(read_text(path))
        if not self.tree or self.tree[0] != "kicad_pcb":
            raise ValueError(f"{path}: not a kicad_pcb file")
        self.netnames = {str(n[1]): str(n[2]) for n in sexp.find(self.tree, "net") if len(n) >= 3}   # KiCad <= 9 net table
        self._layer_table()
        self.items = []      # dicts: kind, layer (canonical), net, uuid, length | area, at
        self.unmapped = []   # (kind, layer name) of copper items on a layer the table does not name
        for kind in ("segment", "arc"):
            for t in sexp.find(self.tree, kind):
                self._track(t, kind)
        for z in sexp.find(self.tree, "zone"):
            self._zone(z)
        for node in self.tree:
            if isinstance(node, list) and node and isinstance(node[0], str) and node[0].startswith("gr_"):
                self._shape(node, node[0][3:], None)
        for fp in sexp.find(self.tree, "footprint") + sexp.find(self.tree, "module"):
            self._footprint(fp)

    # ---- layers
    def _layer_table(self):
        """self.copper (canonical names in stack order) and self.alias (any name an item may use -> canonical name)."""
        layers = sexp.first(self.tree, "layers") or []
        found = []
        for l in layers[1:]:
            if not (isinstance(l, list) and len(l) >= 3):
                continue
            ordinal, name, typ = str(l[0]), str(l[1]), str(l[2])
            if typ not in COPPER_TYPES and not CANON.match(name):
                continue
            if CANON.match(name):
                canon = name
            elif ordinal == "0":
                canon = "F.Cu"                       # KiCad 5 renamed: (0 Top signal) ... (31 Bottom signal)
            elif ordinal == "31":
                canon = "B.Cu"
            else:
                canon = f"In{ordinal}.Cu"
            found.append((canon, [name] + [str(x) for x in l[3:] if not isinstance(x, list)]))
        key = lambda c: (0, 0) if c == "F.Cu" else (2, 0) if c == "B.Cu" else (1, int(c[2:-3]))
        found.sort(key=lambda f: key(f[0]))
        self.copper = [c for c, _ in found]
        self.alias = {}
        for canon, names in found:
            self.alias[canon] = canon
            for n in names:
                self.alias.setdefault(n, canon)

    def _canon(self, name, kind, must=True):
        """Canonical copper name, or None for a non-copper layer. Unknown copper-looking names are recorded (exit 2)."""
        c = self.alias.get(name)
        if c is None and (must or name.endswith(".Cu")):
            self.unmapped.append((kind, name))
        return c

    def _add(self, **it):
        self.items.append(it)

    # ---- nets and geometry
    def _net(self, node):
        n = sexp.first(node, "net")
        if n is None or len(n) < 2:
            return ""
        if len(n) >= 3:                            # (net 3 "name")
            return str(n[2])
        v = n[1]
        if isinstance(v, sexp.Sym) and re.fullmatch(r"\d+", v):   # (net 3) -> net table
            return self.netnames.get(str(v), "")
        return str(v)                              # KiCad 10: (net "name")

    @staticmethod
    def _xy(node, key):
        p = sexp.first(node, key)
        return (float(p[1]), float(p[2])) if p and len(p) >= 3 else None

    @staticmethod
    def _uuid(node):
        u = sexp.first(node, "uuid") or sexp.first(node, "tstamp")
        return str(u[1]) if u else ""

    @staticmethod
    def _pts(node):
        p = sexp.first(node, "pts")
        return [(float(q[1]), float(q[2])) for q in p[1:] if isinstance(q, list) and q[0] == "xy"] if p else []

    def _track(self, t, kind):
        layer = self._canon(str(sexp.first(t, "layer")[1]), kind)
        if layer is None:
            return
        a, b = self._xy(t, "start"), self._xy(t, "end")
        length = arc_length(a, self._xy(t, "mid"), b) if kind == "arc" else math.dist(a, b)
        self._add(kind="track" if kind == "segment" else "arc", layer=layer, net=self._net(t), uuid=self._uuid(t),
                  length=length, at=a)

    def _zone(self, z, move=None):
        if sexp.first(z, "keepout") or sexp.first(z, "rule_area"):
            return
        net = str(sexp.first(z, "net_name")[1]) if sexp.first(z, "net_name") else self._net(z)
        lay = sexp.first(z, "layer") or sexp.first(z, "layers")
        layers = []
        for n in ([str(x) for x in lay[1:]] if lay else []):
            if "*" in n:
                layers += [c for c in self.copper if fnmatch.fnmatchcase(c, n)]
            elif n == "F&B.Cu":
                layers += [c for c in ("F.Cu", "B.Cu") if c in self.copper]
            else:
                c = self._canon(n, "zone")
                if c:
                    layers.append(c)
        poly = sexp.first(z, "polygon")
        pts = self._pts(poly) if poly else []
        if move:
            pts = [move(p) for p in pts]
        for l in layers:
            self._add(kind="zone", layer=l, net=net, uuid=self._uuid(z), area=poly_area(pts), at=bbox(pts))

    def _shape(self, node, shape, move):
        """A gr_* or fp_* item: copper only if its layer is a copper layer."""
        if shape not in SHAPES:
            return
        lay = sexp.first(node, "layer")
        if not lay or len(lay) < 2:
            return
        layer = self._canon(str(lay[1]), "shape", must=False)
        if layer is None:
            return
        move = move or (lambda p: p)
        it = dict(kind="text" if shape == "text" else "shape", layer=layer, net=self._net(node), uuid=self._uuid(node))
        s, e = self._xy(node, "start"), self._xy(node, "end")
        if shape in ("poly", "rect", "circle"):
            if shape == "poly":
                pts = self._pts(node)
            elif shape == "rect":
                pts = [s, (e[0], s[1]), e, (s[0], e[1])]
            else:                                   # (center) (end = a point on the circle)
                c = self._xy(node, "center")
                r = math.dist(c, e)
                pts = [(c[0] - r, c[1] - r), (c[0] + r, c[1] + r)]
                it["area"] = math.pi * r * r
            pts = [move(p) for p in pts]
            it.setdefault("area", poly_area(pts))
            it["at"] = bbox(pts)
        elif shape == "text":
            it["length"], it["at"] = 0.0, move(self._xy(node, "at") or (0.0, 0.0))
        else:
            if shape == "arc" and self._xy(node, "mid") is None and sexp.first(node, "angle"):
                # KiCad 5: (start = centre) (end = arc start) (angle deg)
                it["length"] = math.dist(s, e) * math.radians(abs(float(sexp.first(node, "angle")[1])))
                s = e
            elif shape == "arc":
                it["length"] = arc_length(s, self._xy(node, "mid"), e)
            elif shape == "curve":
                pts = self._pts(node)
                it["length"] = sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
                s = pts[0] if pts else (0.0, 0.0)
            else:
                it["length"] = math.dist(s, e)
            it["at"] = move(s)
        self._add(**it)

    def _footprint(self, fp):
        at = sexp.first(fp, "at")
        ox, oy = (float(at[1]), float(at[2])) if at else (0.0, 0.0)
        rot = math.radians(float(at[3])) if at and len(at) > 3 else 0.0
        c, s = math.cos(rot), math.sin(rot)
        move = lambda p: (ox + p[0] * c + p[1] * s, oy - p[0] * s + p[1] * c)    # KiCad: y down, angle counter-clockwise
        for node in fp:
            if not (isinstance(node, list) and node and isinstance(node[0], str)):
                continue
            if node[0].startswith("fp_"):
                self._shape(node, node[0][3:], move)
            elif node[0] == "zone":
                self._zone(node)                    # footprint zones are stored in board coordinates


def arc_length(a, m, b):
    """Length of the circular arc a -> m -> b (chord length if the points are collinear)."""
    ax, ay = a
    bx, by = m
    cx, cy = b
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return math.dist(a, b)
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    r = math.dist((ux, uy), a)
    ang = lambda p: math.atan2(p[1] - uy, p[0] - ux)
    t0, tm, t1 = ang(a), ang(m), ang(b)
    sweep = (t1 - t0) % (2 * math.pi)
    if (tm - t0) % (2 * math.pi) > sweep:          # the mid point is on the other way round
        sweep = 2 * math.pi - sweep
    return r * sweep


class NetClasses:
    """Net -> set of class names, the way KiCad 6-10 assigns them (plus KiCad 5 blocks in the board)."""

    def __init__(self, board=None):
        self.assigned = defaultdict(set)
        self.patterns = []                          # (pattern, class, compiled anchored regex or None)
        if board is None:
            return
        pro = os.path.splitext(board.path)[0] + ".kicad_pro"
        if os.path.exists(pro):
            ns = json.loads(read_text(pro)).get("net_settings", {})
            for c in ns.get("classes") or []:       # KiCad 6: membership lists
                for n in c.get("nets") or []:
                    self.assigned[n].add(c.get("name", ""))
            for n, cls in (ns.get("netclass_assignments") or {}).items():   # KiCad 7+: a name, KiCad 9+: a list
                self.assigned[n].update(cls if isinstance(cls, list) else [cls])
            for p in ns.get("netclass_patterns") or []:
                pat, cls = p.get("pattern", ""), p.get("netclass", "")
                try:
                    rx = re.compile(pat)
                except re.error:
                    rx = None                       # '+3V3' is no regex; the wildcard match still applies
                self.patterns.append((pat, cls, rx))
        for nc in sexp.find(board.tree, "net_class"):   # KiCad 5
            for a in sexp.find(nc, "add_net"):
                self.assigned[str(a[1])].add(str(nc[1]))

    def of(self, net):
        out = set(self.assigned.get(net, ()))
        for pat, cls, rx in self.patterns:
            if net == pat or fnmatch.fnmatchcase(net, pat) or (rx is not None and rx.fullmatch(net)):
                out.add(cls)
        return out


def looks_like_path(v):
    """A --power-nets value meant as a file: a list extension, or a path with separators and no regex syntax."""
    if LIST_EXT.search(v):
        return True
    return ("/" in v or "\\" in v) and not re.search(r"[\^$*+?()\[\]{}|]|\\[dDwWsSbB.]", v) and \
        os.path.isdir(os.path.dirname(v) or ".")


def read_names(path):
    return [t for t in (strip_comment(l)[0] for l in read_text(path).splitlines()) if t]


def supply_matcher(board, power_nets=None, power_classes=DEFAULT_CLASSES, use_classes=True, power_nets_file=None,
                   power_regex=None, signals=(), supplies=()):
    """Return f(net) -> True for a supply rail. `signals` / `supplies`: nets declared signals / supply rails in the
    allow-list."""
    classes = NetClasses(board if use_classes else None)
    names, regex, default = [], DEFAULT_SUPPLY, True
    if power_nets:
        if os.path.isfile(power_nets):
            power_nets_file = power_nets
        elif looks_like_path(power_nets):
            raise ValueError(f"--power-nets {power_nets!r} looks like a file but does not exist "
                             "(use --power-regex to pass it as a regex)")
        else:
            power_regex = power_nets
    if power_nets_file:
        if not os.path.isfile(power_nets_file):
            raise ValueError(f"--power-nets-file {power_nets_file!r} does not exist")
        names, regex, default = read_names(power_nets_file), None, False
    elif power_regex:
        regex, default = power_regex, False
    rx = re.compile(regex, re.I) if regex else None
    crx = re.compile(power_classes, re.I) if power_classes else None
    sig, sup = set(signals), set(supplies)

    def f(net):
        if not net or is_ground(net) or net in sig:
            return False
        if net in sup or leaf(net) in sup:
            return True
        if crx and any(crx.search(c) for c in classes.of(net)):
            return True
        if any(net == n or leaf(net) == n or fnmatch.fnmatchcase(net, n) or fnmatch.fnmatchcase(leaf(net), n) for n in names):
            return True
        if default and re.search(SIGNAL_SUFFIX, leaf(net), re.I):
            return False
        return bool(rx and rx.search(leaf(net)))
    return f


def read_allow(path):
    """[(layer or '*' or 'signal', net or None, uuid or None, reason)] from a gate B allow-list file."""
    rules = []
    if not path:
        return rules
    by_l = {f"L{i + 1}": c for i, c in enumerate(CU)}
    for n, raw in enumerate(read_text(path).splitlines(), 1):
        line, reason = strip_comment(raw)
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise ValueError(f"{path}:{n}: want '<layer> <net>', '<layer> uuid:<uuid>' or 'signal <net>', got {line!r}")
        lay, what = parts[0], parts[1].strip()
        if lay.lower() in ("signal", "supply"):
            if what.startswith("uuid:"):
                raise ValueError(f"{path}:{n}: '{lay.lower()}' takes a net name, not a uuid")
            rules.append((lay.lower(), what, None, reason))
            continue
        lay = by_l.get(lay.upper(), lay)
        if lay != "*" and lay not in CU:
            raise ValueError(f"{path}:{n}: unknown layer {parts[0]!r}")
        rules.append((lay, None, what[5:], reason) if what.startswith("uuid:") else (lay, what, None, reason))
    return rules


def signals_of(rules):
    return {net: reason for lay, net, _, reason in rules if lay == "signal"}


def supplies_of(rules):
    return {net for lay, net, _, _ in rules if lay == "supply"}


def allowed(item, rules):
    """The approval's reason ('' if none given) when an allow-list line covers this plane-layer item, else None."""
    for lay, net, uid, reason in rules:
        if lay in ("signal", "supply") or lay not in ("*", item["layer"]):
            continue
        if (uid and item["uuid"] == uid) or (net and item["net"] == net):
            return reason
    return None


def check(board, stack="new", supply=None, allow=()):
    """Return (violations, notes): lists of (rule, item)."""
    roles = STACKS[stack]
    sig = signals_of(allow)
    supply = supply or supply_matcher(board, signals=sig, supplies=supplies_of(allow))
    bad, notes = [], []
    for it in board.items:
        role = roles.get(it["layer"])
        net = it["net"]
        if role == "gnd" and not is_ground(net):
            bad.append(("non-GND copper on the ground plane", it))
        elif role == "sig" and supply(net):
            bad.append(("supply rail on an inner signal layer (power goes on L5, overflow on L1/L6)", it))
        elif role == "sig" and net in sig:
            notes.append((f"declared a signal in the allow-list ({sig[net] or 'no reason given'})", it))
        elif role == "sig" and is_ground(net) and "area" in it:
            notes.append(("GND pour on an inner signal layer: allowed, check it leaves the routing channels open", it))
        elif role == "plane" and it["kind"] != "zone":
            reason = allowed(it, allow)
            if reason is not None:
                notes.append(("on a plane layer, approved in the allow-list", it))
            else:
                bad.append(("on a plane layer, not in the gate B allow-list", it))
    return bad, notes


def describe(it):
    if "area" in it:
        x0, y0, x1, y1 = it["at"] or (0, 0, 0, 0)
        size, where = f"{it['area']:.1f} mm2", f"({x0:.2f},{y0:.2f})-({x1:.2f},{y1:.2f})"
    else:
        size, where = f"{it['length']:.2f} mm", f"({it['at'][0]:.2f},{it['at'][1]:.2f})"
    return f"{LNAME[it['layer']]} {it['layer']:6s} {it['net'] or '<no net>':14s} {it['kind']:5s} {size:>11s} at {where}"


def summary(rows):
    """One line per (layer, net, kind): count and total length or area."""
    tot = defaultdict(lambda: [0, 0.0, False])
    for _, it in rows:
        t = tot[(LNAME[it["layer"]], it["net"] or "<no net>", it["kind"])]
        t[0] += 1
        t[1] += it.get("area", it.get("length", 0.0))
        t[2] = t[2] or "area" in it
    return [f"      {l} {net:14s} {kind:5s} x{n:<4d} {size:8.1f} " + ("mm2" if area else "mm")
            for (l, net, kind), (n, size, area) in sorted(tot.items())]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("board")
    ap.add_argument("--stack", choices=sorted(STACKS), default="new")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--power-nets", help="a file of net names / glob patterns if it exists, else a regex (a missing file is an error)")
    g.add_argument("--power-nets-file", help="file of supply-rail net names / glob patterns (replaces the name pattern)")
    g.add_argument("--power-regex", help="regex for supply-rail names (replaces the name pattern)")
    ap.add_argument("--power-classes", default=DEFAULT_CLASSES, help="regex for power net-class names ('' = ignore classes)")
    ap.add_argument("--allow", help="gate B allow-list: approved tracks on plane layers, nets declared signals")
    ap.add_argument("--quiet", action="store_true", help="summary only, no line per violation")
    a = ap.parse_args(argv)
    global CU, LNAME
    CU = list(STACKS[a.stack].keys())               # this stack's copper, top to bottom (6 or 8 layers)
    LNAME = {k: f"L{i + 1}" for i, k in enumerate(CU)}
    try:
        b = Board(a.board)
        rules = read_allow(a.allow)
        sup = supply_matcher(b, a.power_nets, a.power_classes, use_classes=bool(a.power_classes),
                             power_nets_file=a.power_nets_file, power_regex=a.power_regex, signals=signals_of(rules),
                             supplies=supplies_of(rules))
    except (OSError, ValueError, IndexError, TypeError, re.error) as e:
        print("LAYER RULES: cannot read input:", e)
        return 2
    if sorted(b.copper) != sorted(CU):
        print(f"LAYER RULES: {a.board} has copper {b.copper or 'none found in its layer table'}, "
              f"the {a.stack} stack has {len(CU)} layers ({', '.join(CU)})")
        return 2
    if b.unmapped:
        names = sorted({f"{k} on {l!r}" for k, l in b.unmapped})
        print(f"LAYER RULES: {len(b.unmapped)} copper item(s) on layers the layer table does not name: {', '.join(names)}")
        return 2
    # every net-class pattern must name a net on the board (list 4 item 6: bare 'BAT_F' never matched '/BAT_F')
    names = set(b.netnames.values()) | {it.get("net") for it in b.items if it.get("net")}
    stack_ = [b.tree]
    while stack_:                                   # every (net ...) node anywhere: pads carry (net "NAME")
        node = stack_.pop()
        if isinstance(node, list):
            if node and str(node[0]) == "net" and len(node) >= 2:
                names.add(str(node[-1]))
            stack_.extend(x for x in node if isinstance(x, list))
    nc = NetClasses(b)
    unmatched = [pat for pat, cls, rx in nc.patterns
                 if names and not any(n == pat or fnmatch.fnmatchcase(n, pat) for n in names)]
    if unmatched:
        print(f"LAYER RULES: {len(unmatched)} net-class pattern(s) match no net on the board: {unmatched[:12]}")
        return 2
    bad, notes = check(b, a.stack, sup, rules)
    print(f"Layer rules ({a.stack} stack) on {os.path.basename(a.board)}: {len(b.items)} copper items checked")
    for kind, rows in (("VIOLATION", bad), ("note", notes)):
        if not rows:
            continue
        by_rule = defaultdict(list)
        for rule, it in rows:
            by_rule[rule].append((rule, it))
        for rule, rs in by_rule.items():
            print(f"{kind}S: {rule}: {len(rs)}" if kind == "VIOLATION" else f"notes: {rule}: {len(rs)}")
            if kind == "VIOLATION" and not a.quiet:
                for _, it in rs:
                    print("   ", describe(it), it["uuid"])
            print("\n".join(summary(rs)))
    if bad:
        print(f"LAYER RULES FAILED: {len(bad)} violation(s)")
        return 1
    print("LAYER RULES OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
