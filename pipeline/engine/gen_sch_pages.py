"""Readable schematic: one page per functional group, passives drawn at the pin they serve, with real wires.

A board asks for it with `SCH_STYLE = "pages"` in board.py (the default, "sheet", is gen_sch.py's single sheet of
label stubs). Same input as gen_sch.py (design.py: PARTS, GROUPS, POWER_NETS, FLAGGED, BOARD). Nothing is hand-placed,
so a re-run gives the same drawing. Writes <name>.kicad_sch (the contents page), one <name>_<page>.kicad_sch a page,
<name>.kicad_sym and sch_pages.json (the page files, for the gate hashes and the review copies). SCH_OUT sends the
files to another folder (tests, a trial drawing of a frozen board).

Net names: a net that stays on one page is '/<page>/NAME' in KiCad, one that leaves it is 'NAME'. The engine looks
nets up by their bare name (netnames.bare), and check_netlist.py proves the drawing against design.py pin by pin.

Drawing rules
- A root sheet lists the pages; each group of design.GROUPS is one sub-sheet, sized to its content (A4 to A0).
  design.SCH_GROUPS moves listed parts to pages of their own (the schematic only; placement keeps design.GROUPS).
- A net that stays on one page carries a local label; a net that leaves the page carries a global label (a flag).
  Supply nets end in power symbols: rails point up, ground points down.
- Every two-pin part (R, C, L, D ...) is drawn in a "cell" that starts at the IC pin on its net: parts to a rail go
  up, parts to ground go down, a series part sits in line and its far net carries on to the right. A wire runs from
  the pin to its cell. Adjacent pins on one net are joined.
- Parts that touch no IC pin of their page are drawn the same way from a label or a power symbol (supply strips).
"""
import json
import os
import sys

import sexp
from sexp import Sym as S
import gen_sch as GS
from gen_sch import lib_symbol, pins_of, sym_bbox, rot_xy, uid, font
import design
from design import PARTS, POWER_NETS, FLAGGED, GROUPS, BOARD
from symdefs import box_symbols


def sch_groups(groups):
    """design.SCH_GROUPS {page: [roles]}: schematic-only pages, so one circuit reads on one page (a power stage, one
    motor port) while the placement groups stay as they are. A page sits right after the group its first part came
    from; a group left empty is dropped (cs_satpower gate P review, 2026-11-18: L1 and its FETs on two pages)."""
    extra = getattr(design, "SCH_GROUPS", {})
    if not extra:
        return groups
    role = design.ROLE
    page_of = {role[r]: page for page, roles in extra.items() for r in roles}
    out = {}
    for gname, refs in groups.items():
        out[gname] = [r for r in refs if r not in page_of]
        for page, roles in extra.items():
            if page not in out and any(page_of.get(r) == page for r in refs):
                out[page] = [role[r] for r in roles]
    return {k: v for k, v in out.items() if v}


GROUPS = sch_groups(GROUPS)

OUT = os.environ.get("SCH_OUT") or GS.PRJ
PROJECT = BOARD["name"]
G = 2.54
CH = 1.2                                                          # mm per character at size 1.27 (measured on a plot)
DIR = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}       # schematic frame (y down); 90 is up
TITLES = getattr(design, "GROUP_TITLES", {})
ROOT = GS.ROOT
PAPERS = [("A4", 297, 210), ("A3", 420, 297), ("A2", 594, 420), ("A1", 841, 594), ("A0", 1189, 841)]


def g(v):
    return round(v / G) * G


def gup(v):
    return -(-v // G) * G if v > 0 else 0.0


def tw(text):
    return len(text) * CH


# ---------------------------------------------------------------- the design, indexed
GROUP_OF = {r: gname for gname, refs in GROUPS.items() for r in refs}
NET_PINS = {}                                                     # net -> [(ref, pin)]
for _r, _p in PARTS.items():
    for _n, _net in _p["pins"].items():
        if _net is not None:
            NET_PINS.setdefault(_net, []).append((_r, _n))
NET_GROUPS = {n: {GROUP_OF[r] for r, _ in pins} for n, pins in NET_PINS.items()}
_cache = {}
try:                                                              # placement.ANCHOR: role -> (role, pad[, mm]) or (x, y)
    import placement as _PL
    _ANCHOR, _ROLE = getattr(_PL, "ANCHOR", {}), getattr(design, "ROLE", {})
except Exception:                                                 # a board with no placement yet
    _ANCHOR, _ROLE = {}, {}
_ROLE_OF = {ref: role for role, ref in _ROLE.items()}


def pin_anchor(ref):
    """(ref, pad) of the IC pin this part is placed at on the board (its placement anchor, followed through other
    small parts), or None."""
    role = _ROLE_OF.get(ref)
    for _ in range(6):
        a = _ANCHOR.get(role)
        if not a or not isinstance(a[0], str) or a[0] not in _ROLE:
            return None
        if kind(_ROLE[a[0]]) == "anchor":
            return _ROLE[a[0]], str(a[1])
        role = a[0]
    return None


def symdata(lib):
    if lib not in _cache:
        s = lib_symbol(lib)
        _cache[lib] = (s, pins_of(s), sym_bbox(s))
    return _cache[lib]


def kind(ref):
    """'inline' (two-pin Device part), 'tag' (one-pin part) or 'anchor'."""
    p = PARTS[ref]
    n = len(p["pins"])
    if n == 1:
        return "tag"
    if n == 2 and p["lib"].startswith("Device:"):
        return "inline"
    return "anchor"


GLOBAL_NETS = {n for n, gs in NET_GROUPS.items() if len(gs) > 1}  # nets that leave their page (grows in build())
MAX_PAPER = os.environ.get("SCH_MAX_PAPER", "A3")                 # a group that needs more is split into pages


def scope(net):
    if net in POWER_NETS:
        return "power"
    return "global" if net in GLOBAL_NETS else "local"


def is_gnd(net):
    return POWER_NETS.get(net) == "power:GND"


def lab_w(net):
    """Room a label of this net takes along its wire."""
    if net is None:
        return 2.0
    if net in POWER_NETS:
        return 5.0 + tw(net)
    return tw(net) + (5.0 if scope(net) == "global" else 1.5)


# ---------------------------------------------------------------- one sheet's drawing primitives
_pwr = [0]


class Sheet:
    def __init__(self, key, path):
        self.key, self.path, self.items, self.lib, self.n = key, path, [], {}, 0
        self.nets = set()

    def _u(self, *k):
        self.n += 1
        return uid(self.key, self.n, *k)

    def wire(self, x1, y1, x2, y2):
        if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
            return
        self.items.append([S("wire"), [S("pts"), [S("xy"), x1, y1], [S("xy"), x2, y2]],
                           [S("stroke"), [S("width"), 0], [S("type"), S("default")]], [S("uuid"), self._u("w")]])

    def junc(self, x, y):
        self.items.append([S("junction"), [S("at"), x, y], [S("diameter"), 0], [S("color"), 0, 0, 0, 0],
                           [S("uuid"), self._u("j")]])

    def nc(self, x, y):
        self.items.append([S("no_connect"), [S("at"), x, y], [S("uuid"), self._u("nc")]])

    def text(self, t, x, y, size=1.27, just="left bottom"):
        self.items.append([S("text"), t, [S("exclude_from_sim"), S("no")], [S("at"), x, y, 0],
                           font(size=size, justify=just), [S("uuid"), self._u("t")]])

    def end(self, net, x, y, out):
        """Finish a wire end at (x, y) that points `out`: power symbol, global flag or local label."""
        if net is None:
            return self.nc(x, y)
        self.nets.add(net)
        if net in POWER_NETS:
            up_rot = {0: 270, 180: 90, 90: 0, 270: 180}[out]
            return self.power(net, x, y, (up_rot + 180) % 360 if is_gnd(net) else up_rot, out)
        just = "left" if out in (0, 90) else "right"
        if scope(net) == "global":
            self.items.append([S("global_label"), net, [S("shape"), S("passive")], [S("at"), x, y, out],
                               font(justify=just), [S("uuid"), self._u("gl")],
                               [S("property"), "Intersheetrefs", "${INTERSHEET_REFS}", [S("at"), 0, 0, 0], font(hide=True)]])
        else:
            self.items.append([S("label"), net, [S("at"), x, y, out], font(justify=just + " bottom"),
                               [S("uuid"), self._u("ll")]])

    def power(self, net, x, y, rot, out):
        _pwr[0] += 1
        lib_id = POWER_NETS[net]
        sym, pins, _ = symdata(lib_id)
        self.lib[lib_id] = sym
        ref = f"#PWR{_pwr[0]:04d}"
        dx, dy = DIR[out]
        d = 4.6                                                   # value text beyond the symbol
        if dy:
            vx, vy, ang = x, y + dy * d, 0
        else:
            vx, vy, ang = x + dx * (d - 0.6 + tw(net) * 0.8 / 2), y - 1.0, 0
        vang = 90 if rot in (90, 270) else 0
        self.items.append(
            [S("symbol"), [S("lib_id"), lib_id], [S("at"), x, y, rot], [S("unit"), 1], [S("exclude_from_sim"), S("no")],
             [S("in_bom"), S("no")], [S("on_board"), S("no")], [S("dnp"), S("no")], [S("uuid"), self._u("pwr")],
             [S("property"), "Reference", ref, [S("at"), x, y, 0], font(hide=True)],
             [S("property"), "Value", net, [S("at"), vx, vy, vang], font(size=1.0)],
             [S("property"), "Footprint", "", [S("at"), x, y, 0], font(hide=True)],
             *[[S("pin"), n, [S("uuid"), self._u("pp", n)]] for n in pins],
             [S("instances"), [S("project"), PROJECT, [S("path"), self.path, [S("reference"), ref], [S("unit"), 1]]]]])

    def flag(self, net, x, y):
        sym, pins, _ = symdata("power:PWR_FLAG")
        self.lib["power:PWR_FLAG"] = sym
        _pwr[0] += 1
        ref = f"#FLG{_pwr[0]:04d}"
        self.items.append(
            [S("symbol"), [S("lib_id"), "power:PWR_FLAG"], [S("at"), x, y, 0], [S("unit"), 1],
             [S("exclude_from_sim"), S("no")], [S("in_bom"), S("no")], [S("on_board"), S("no")], [S("dnp"), S("no")],
             [S("uuid"), self._u("flg")],
             [S("property"), "Reference", ref, [S("at"), x, y, 0], font(hide=True)],
             [S("property"), "Value", "PWR_FLAG", [S("at"), x, y - 3, 0], font(hide=True)],
             *[[S("pin"), n, [S("uuid"), self._u("fp", n)]] for n in pins],
             [S("instances"), [S("project"), PROJECT, [S("path"), self.path, [S("reference"), ref], [S("unit"), 1]]]]])

    def symbol(self, ref, x, y, rot, ref_at, val_at):
        """ref_at / val_at: (x, y, justify) of the two texts (always drawn horizontal)."""
        p = PARTS[ref]
        sym, pins, _ = symdata(p["lib"])
        self.lib[p["lib"]] = sym
        GS.check_pins_visible(sym, ref)
        fa = 90 if rot in (90, 270) else 0
        flip = (fa + rot) % 360 == 180                            # KiCad turns such a text over: swap its side

        def eff(at):
            j = at[2] if len(at) > 2 else None
            if j and flip:
                j = {"left": "right", "right": "left"}[j]
            return font(justify=j)
        props = []
        for k, v in (("Reference", ref), ("Value", p["value"]), ("Footprint", p["fp"]), ("Datasheet", p.get("ds", "")),
                     ("Description", p["desc"]), ("MPN", p.get("mpn", "")), ("LCSC", p.get("lcsc", ""))):
            if k == "Reference":
                props.append([S("property"), k, v, [S("at"), ref_at[0], ref_at[1], fa], eff(ref_at)])
            elif k == "Value":
                props.append([S("property"), k, v, [S("at"), val_at[0], val_at[1], fa], eff(val_at)])
            else:
                props.append([S("property"), k, v, [S("at"), x, y, 0], font(hide=True)])
        self.items.append(
            [S("symbol"), [S("lib_id"), p["lib"]], [S("at"), x, y, rot], [S("unit"), 1], [S("exclude_from_sim"), S("no")],
             [S("in_bom"), S("no" if p.get("no_bom") or p.get("hand") else "yes")], [S("on_board"), S("yes")],
             [S("dnp"), S("yes" if p.get("dnp") else "no")], [S("uuid"), uid("sym", ref)], *props,
             *[[S("pin"), n, [S("uuid"), uid("pin", ref, n)]] for n in pins],
             [S("instances"), [S("project"), PROJECT, [S("path"), self.path, [S("reference"), ref], [S("unit"), 1]]]]])


# ---------------------------------------------------------------- placing two-pin and one-pin parts by direction
def two_pin(ref, entry_pin, px, py, out):
    """Place a two-pin part with `entry_pin` at (px, py) and its other pin further along `out`.
    Returns (x, y, rot, (exit x, exit y), length)."""
    _, pins, _ = symdata(PARTS[ref]["lib"])
    (other,) = [n for n in pins if n != entry_pin]
    e, o = pins[entry_pin], pins[other]
    for rot in (0, 90, 180, 270):
        ex, ey = rot_xy(e[0], e[1], rot)
        ox, oy = rot_xy(o[0], o[1], rot)
        vx, vy = ox - ex, -(oy - ey)
        ln = abs(vx) + abs(vy)
        if abs(vx * vy) < 1e-6 and (round(vx / ln), round(vy / ln)) == DIR[out]:
            x, y = px - ex, py + ey
            return x, y, rot, (x + ox, y - oy), ln
    raise SystemExit(f"{ref}: cannot turn its pins along {out}")


def part_len(ref):
    _, pins, _ = symdata(PARTS[ref]["lib"])
    (a, b) = list(pins.values())
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def one_pin(ref, px, py, out):
    """Place a one-pin part with its pin at (px, py) and its body further along `out`. Returns (x, y, rot)."""
    _, pins, _ = symdata(PARTS[ref]["lib"])
    (n, (ax, ay, ang)), = pins.items()
    for rot in (0, 90, 180, 270):
        body = (ang + rot) % 360                                  # symbol frame, y up: 90 is up
        if body == out:
            rx, ry = rot_xy(ax, ay, rot)
            return px - rx, py + ry, rot
    raise SystemExit(f"{ref}: cannot turn its pin")


def txt_w(ref):
    return max(tw(ref), tw(PARTS[ref]["value"]))


# ---------------------------------------------------------------- cells: a net's parts drawn along a trunk
class El:
    """One piece of a trunk. w along the trunk; up / down above and below it. draw(sheet, x, y, sx)."""
    w = up = down = 0.0
    first = last = False                                          # no trunk before / after this piece


class Wire(El):
    def __init__(self, w):
        self.w = w

    def draw(self, sh, x, y, sx):
        sh.wire(x, y, x + sx * self.w, y)


class LocalLabel(El):
    def __init__(self, net):
        self.net, self.w, self.up = net, gup(tw(net) + 2.0), 2.6

    def draw(self, sh, x, y, sx):
        x2 = x + sx * self.w
        sh.wire(x, y, x2, y)
        sh.end(self.net, min(x, x2), y, 0)


class TeeFlag(El):
    """A global label on a spur above the trunk (the trunk carries on)."""
    def __init__(self, net):
        self.net, self.w, self.up = net, gup(lab_w(net) + G), 2 * G + 1.6

    def draw(self, sh, x, y, sx):
        jx = x if self.first else x + sx * G
        sh.wire(x, y, jx, y); sh.wire(jx, y, x + sx * self.w, y)
        if not self.first:
            sh.junc(jx, y)
        sh.wire(jx, y, jx, y - 2 * G)
        sh.end(self.net, jx, y - 2 * G, 0 if sx > 0 else 180)


class EndFlag(El):
    def __init__(self, net):
        self.net, self.w, self.up, self.down = net, gup(G + lab_w(net)), 1.6, 1.6

    def draw(self, sh, x, y, sx):
        sh.wire(x, y, x + sx * G, y)
        sh.end(self.net, x + sx * G, y, 0 if sx > 0 else 180)


class PowerTap(El):
    """A supply net's symbol on a spur (rail up, ground down); the trunk carries on."""
    def __init__(self, net, last=False):
        self.net, self.last = net, last
        self.first = False
        self.w = gup(max(2 * G, tw(net) / 2 + G + 1.0))
        self.up, self.down = (1.0, 2 * G + 5.0) if is_gnd(net) else (2 * G + 5.5, 1.0)

    def draw(self, sh, x, y, sx):
        jx = x if self.first else x + sx * G
        sh.wire(x, y, jx, y)
        if not self.last:
            sh.wire(jx, y, x + sx * self.w, y)
            if not self.first:
                sh.junc(jx, y)
        if is_gnd(self.net):
            sh.wire(jx, y, jx, y + G); sh.end(self.net, jx, y + G, 270)
        else:
            sh.wire(jx, y, jx, y - G); sh.end(self.net, jx, y - G, 90)


class Shunts(El):
    """One column: a part up to a rail and/or a part down to ground, from one point of the trunk."""
    def __init__(self, net, up, down):
        self.net, self.pu, self.pd = net, up, down
        t = max(txt_w(r) for r, _ in (up, down) if r)
        self.w = gup(max(4 * G, G + 2.8 + t + 1.5))
        self.up = (G + part_len(up[0]) + 7.5) if up[0] else 0.0
        self.down = (G + part_len(down[0]) + 7.0) if down[0] else 0.0

    def draw(self, sh, x, y, sx):
        x2 = x + sx * self.w
        jx = min(x, x2) + G
        if not self.first:
            sh.wire(x, y, jx, y)
        if not self.last:
            sh.wire(jx, y, x2, y)
        if (not self.first) + (not self.last) + bool(self.pu[0]) + bool(self.pd[0]) >= 3:
            sh.junc(jx, y)
        for (ref, other), out in ((self.pu, 90), (self.pd, 270)):
            if not ref:
                continue
            dy = DIR[out][1]
            sh.wire(jx, y, jx, y + dy * G)
            entry = [n for n, nt in PARTS[ref]["pins"].items() if nt == self.net][0]
            px, py, rot, (qx, qy), ln = two_pin(ref, entry, jx, y + dy * G, out)
            cx, cy = jx + 2.8, y + dy * (G + ln / 2)
            sh.symbol(ref, px, py, rot, (cx, cy - 1.2, "left"), (cx, cy + 1.2, "left"))
            sh.end(other, qx, qy, out)


class Tag(El):
    """A one-pin part (test point, single-pin header) on a spur above the trunk."""
    def __init__(self, ref):
        self.ref = ref
        self.w = gup(max(3 * G, G + 2.5 + txt_w(ref) + 1.5))
        self.up = G + 6.5

    def draw(self, sh, x, y, sx):
        x2 = x + sx * self.w
        jx = min(x, x2) + G
        if not self.first:
            sh.wire(x, y, jx, y)
        if not self.last:
            sh.wire(jx, y, x2, y)
        if not self.first and not self.last:
            sh.junc(jx, y)
        sh.wire(jx, y, jx, y - G)
        px, py, rot = one_pin(self.ref, jx, y - G, 90)
        cx = jx + 2.5
        sh.symbol(self.ref, px, py, rot, (cx, y - G - 3.2, "left"), (cx, y - G - 0.9, "left"))


class Series(El):
    """A part in line with the trunk, then its far net."""
    def __init__(self, ref, entry, child):
        self.ref, self.entry, self.child = ref, entry, child
        ln = part_len(ref)
        self.lead = g(max(G, (gup(max(ln + 2 * G, txt_w(ref) + 2.0)) - ln) / 2))
        self.pw = 2 * self.lead + ln
        self.w = self.pw + child.w
        self.up, self.down = max(4.4, child.up), max(4.6, child.down)

    def draw(self, sh, x, y, sx):
        out = 0 if sx > 0 else 180
        a = x + sx * self.lead
        sh.wire(x, y, a, y)
        px, py, rot, (qx, qy), ln = two_pin(self.ref, self.entry, a, y, out)
        cx = (a + qx) / 2
        sh.symbol(self.ref, px, py, rot, (cx, y - 2.9), (cx, y + 3.2))
        b = qx + sx * self.lead
        sh.wire(qx, qy, b, y)
        self.child.draw(sh, b, y, sx)


class Node(El):
    """All the parts of one net, laid along a trunk; extra series parts branch to rows below."""
    def __init__(self, els, main, branches):
        self.els, self.main, self.branches = els, main, branches
        nb = len(branches)
        line = els + ([main] if main else [])
        self.linew = sum(e.w for e in els) + nb * G
        self.up = max([e.up for e in line] + [0.0])
        self.main_down = max([e.down for e in line] + [0.0])
        self.rows, off = [], gup(self.main_down)
        for b in branches:
            off += gup(b.up) + G
            self.rows.append(off)
            off += gup(b.down)
        self.down = off if branches else self.main_down
        w = self.linew + (main.w if main else 0.0)
        for i, b in enumerate(branches):                          # branch i drops at column (nb - 1 - i)
            w = max(w, sum(e.w for e in els) + (nb - 1 - i) * G + b.w)
        self.w = w

    def draw(self, sh, x, y, sx):
        for e in self.els:
            e.draw(sh, x, y, sx)
            x += sx * e.w
        nb = len(self.branches)
        for k in range(nb):                                       # drop columns, the lowest row first
            i = nb - 1 - k
            x2 = x + sx * G
            sh.wire(x, y, x2, y)
            sh.junc(x, y)
            sh.wire(x, y, x, y + self.rows[i])
            self.branches[i].draw(sh, x, y + self.rows[i], sx)
            x = x2
        if self.main:
            self.main.draw(sh, x, y, sx)


class Builder:
    """Claims a group's inline and tag parts into cells."""
    def __init__(self, gname):
        self.g = gname
        self.free = [r for r in GROUPS[gname] if kind(r) != "anchor"]
        self.anchor_nets = {net for r in GROUPS[gname] if kind(r) == "anchor" for net in PARTS[r]["pins"].values() if net}
        self.done = set()

    def on(self, net):
        return [r for r in self.free if r not in self.done and net in PARTS[r]["pins"].values()]

    def has(self, net):
        return bool(self.on(net))

    def supply_cell(self, ref, pads, net):
        """The rail-to-ground parts placed at these supply pins of `ref` (the board's placement anchors), as a cell."""
        mine = []
        for r in self.on(net):
            nets = list(PARTS[r]["pins"].values())
            if kind(r) == "inline" and len(set(nets)) == 2 and any(is_gnd(n) for n in nets) \
                    and pin_anchor(r) in [(ref, p) for p in pads]:
                mine.append(r)
        if not mine:
            return None
        self.done.update(mine)
        els = [PowerTap(net)] + [Shunts(net, (None, None), (r, [n for n in PARTS[r]["pins"].values() if n != net][0]))
                                 for r in mine]
        els[-1].last = True
        return Node(els, None, [])

    def node(self, net, root=False, wired=False):
        """Cell of `net`. root: the first net of a cell; wired: a wire brings the net in (an IC pin)."""
        power = net in POWER_NETS
        ups, downs, tags, series = [], [], [], []
        claim = root or net not in self.anchor_nets
        if claim:
            for r in self.on(net):
                pins = PARTS[r]["pins"]
                if kind(r) == "tag":
                    self.done.add(r); tags.append(r)
                    continue
                entry = [n for n, nt in pins.items() if nt == net][0]
                other = [nt for n, nt in pins.items() if n != entry][0]
                if power and other not in POWER_NETS and other is not None:
                    continue                                      # drawn from its signal side
                self.done.add(r)
                if other is None or other == net:
                    downs.append((r, other))
                elif other in POWER_NETS and not (power and not is_gnd(other)):
                    (downs if is_gnd(other) else ups).append((r, other))
                else:
                    series.append((r, entry, other))
        els = []
        kids = []
        for r, entry, other in series:
            if other in POWER_NETS:
                child = Node([PowerTap(other, last=True)], None, [])
            else:
                child = self.node(other)
            kids.append(Series(r, entry, child))
        cols = []
        for i in range(max(len(ups), len(downs))):
            cols.append(Shunts(net, ups[i] if i < len(ups) else (None, None), downs[i] if i < len(downs) else (None, None)))
        cols += [Tag(r) for r in tags]
        if power:
            els = [PowerTap(net)] + cols
        elif not cols and not kids:
            els = [EndFlag(net)]
        elif scope(net) == "local":
            els = [LocalLabel(net)] + cols
        elif kids:
            els = [TeeFlag(net)] + cols
        else:
            els = cols + [EndFlag(net)]
        if not kids:
            els[-1].last = True
        if root and not wired:
            els[0].first = True
        return Node(els, kids[0] if kids else None, kids[1:])


# ---------------------------------------------------------------- an IC with its pins, labels and cells
class Block:
    """Something to put on a page: draw(sheet, x, y) with its box's top-left corner at (x, y)."""
    w = h = 0.0
    keep = False                                                  # stays on the page of the block before it


class CellBlock(Block):
    def __init__(self, node):
        self.node, self.w, self.h = node, node.w + G, gup(node.up) + gup(node.down) + G

    def draw(self, sh, x, y):
        self.node.draw(sh, g(x), g(y + gup(self.node.up)), 1)


class FlagBlock(Block):
    def __init__(self, net):
        self.net, self.w, self.h = net, gup(max(4 * G, lab_w(net) + G)), 8 * G

    def draw(self, sh, x, y):
        x, y = g(x + G), g(y + 3 * G)
        sh.flag(self.net, x, y)
        sh.wire(x, y, x, y + G)
        if self.net in POWER_NETS:
            sh.power(self.net, x, y + G, 0 if is_gnd(self.net) else 180, 270)
        else:
            sh.end(self.net, x, y + G, 270)


class AnchorBlock(Block):
    def __init__(self, ref, B):
        self.ref = ref
        p = PARTS[ref]
        _, pins, (bx0, bx1, by0, by1) = symdata(p["lib"])
        self.box = (bx0, bx1, -by1, -by0)                         # schematic frame
        side = {0: [], 90: [], 180: [], 270: []}
        for n, (px, py, ang) in pins.items():
            if n not in p["pins"]:
                raise SystemExit(f"{ref} pin {n} not assigned in design.py")
            side[(ang + 180) % 360].append((n, px, -py, p["pins"][n]))
        self.plain, self.cells, self.joins = [], {0: [], 180: []}, []
        ext = {0: bx1, 180: -bx0, 90: by1, 270: -by0}
        for out, lst in side.items():
            dx, dy = DIR[out]
            lst.sort(key=lambda t: (t[2], t[1]))
            runs = []
            for t in lst:
                if out in (0, 180) and runs and runs[-1][-1][3] == t[3] and t[3] is not None \
                        and abs(t[2] - runs[-1][-1][2] - G) < 1e-6 and abs(t[1] - runs[-1][-1][1]) < 1e-6:
                    runs[-1].append(t)
                else:
                    runs.append([t])
            for run in runs:
                n, px, py, net = run[0]
                ex, ey = px + dx * G, py + dy * G
                if net is None:
                    self.plain.append((px, py, None, out))
                    continue
                for (_, qx, qy, _) in run:
                    self.joins.append((qx, qy, qx + dx * G, qy + dy * G))
                for a, b in zip(run, run[1:]):
                    self.joins.append((a[1] + dx * G, a[2], b[1] + dx * G, b[2]))
                    if b is not run[-1]:
                        self.joins.append(("j", b[1] + dx * G, b[2]))
                sup = B.supply_cell(ref, [t[0] for t in run], net) \
                    if out in (0, 180) and net in POWER_NETS and not is_gnd(net) else None
                if sup:
                    if len(run) > 1:
                        self.joins.append(("j", ex, ey))
                    self.cells[out].append([ex, ey, net, sup])
                elif out in (0, 180) and net is not None and net not in POWER_NETS and B.has(net):
                    if len(run) > 1:
                        self.joins.append(("j", ex, ey))
                    self.cells[out].append([ex, ey, net, B.node(net, root=True, wired=True)])
                else:
                    if net is not None and net not in POWER_NETS and out in (0, 180):
                        self.joins.append((ex, ey, ex + dx * G, ey))
                        self.plain.append((ex + dx * G, ey, net, out))
                    elif net is not None and net not in POWER_NETS:   # a top or bottom pin: its label reads level
                        self.plain.append((ex, ey, net, 0))
                        ext[0] = max(ext[0], ex + lab_w(net))
                        ext[out] = max(ext[out], abs(ey) + 3.0)
                        continue
                    else:
                        self.plain.append((ex, ey, net, out))
                    ext[out] = max(ext[out], (abs(ex) if dx else abs(ey)) + G + lab_w(net))
        # fan the cells of each side
        self.routes = []
        for out in (0, 180):
            cs = self.cells[out]
            if not cs:
                continue
            sx = DIR[out][0]
            lab = max([lab_w(net) + G for (_, _, net, o) in self.plain if o == out] + [0.0])
            ex0 = abs(cs[0][0])
            hs = [gup(c[3].up) + gup(c[3].down) + G for c in cs]
            top = g(sum(c[1] for c in cs) / len(cs) - sum(hs) / 2)
            ycs, yy = [], top
            for c, h in zip(cs, hs):
                ycs.append(g(yy + gup(c[3].up)))
                yy += h
            ups = [i for i, c in enumerate(cs) if ycs[i] < c[1] - 1e-6]
            dns = [i for i, c in enumerate(cs) if ycs[i] > c[1] + 1e-6]
            lane = {}
            for k, i in enumerate(ups):
                lane[i] = k
            for k, i in enumerate(reversed(dns)):
                lane[i] = k
            nl = max(len(ups), len(dns))
            xl0 = gup(ex0 + lab + (G if lab else 0.0))
            xc = xl0 + (nl + 1) * G
            for i, c in enumerate(cs):
                self.routes.append((out, c, ycs[i], sx * (xl0 + (lane[i] + 1) * G) if i in lane else None, sx * xc))
            ext[out] = max(ext[out], xc + max(c[3].w for c in cs) + G)
            ext[90] = max(ext[90], -(top - G))
            ext[270] = max(ext[270], yy)
        self.text_right = bool(side[90] or side[270]) and not side[0]
        if self.text_right:                                       # reference and value beside the body
            ext[0] = max(ext[0], bx1 + 1.5 + max(tw(ref), tw(p["value"])))
        else:                                                     # ... or above it
            ext[90] = max(ext[90], -self.box[2] + 7.0)
        self.ext = ext
        self.w, self.h = gup(ext[180] + ext[0] + 2 * G), gup(ext[90] + ext[270] + G)

    def draw(self, sh, x, y):
        ox, oy = g(x + self.ext[180] + G), g(y + self.ext[90])
        bx0, bx1, by0, by1 = self.box
        t = max(tw(self.ref), tw(PARTS[self.ref]["value"]))
        if self.text_right:
            sh.symbol(self.ref, ox, oy, 0, (ox + bx1 + 1.5, oy - 1.2, "left"), (ox + bx1 + 1.5, oy + 1.2, "left"))
        else:
            cx = ox + bx0
            sh.symbol(self.ref, ox, oy, 0, (cx, oy + by0 - 4.4, "left"), (cx, oy + by0 - 2.0, "left"))
        for j in self.joins:
            if j[0] == "j":
                sh.junc(ox + j[1], oy + j[2])
            else:
                sh.wire(ox + j[0], oy + j[1], ox + j[2], oy + j[3])
        for ex, ey, net, out in self.plain:
            sh.end(net, ox + ex, oy + ey, out)
        for out, (ex, ey, net, node), yc, lx, xc in self.routes:
            sx = DIR[out][0]
            if lx is None:
                sh.wire(ox + ex, oy + ey, ox + xc, oy + ey)
            else:
                sh.wire(ox + ex, oy + ey, ox + lx, oy + ey)
                sh.wire(ox + lx, oy + ey, ox + lx, oy + yc)
                sh.wire(ox + lx, oy + yc, ox + xc, oy + yc)
            node.draw(sh, ox + xc, oy + yc, sx)


# ---------------------------------------------------------------- pages
def block_nets(b):
    t = Sheet("probe", "/x")
    b.draw(t, 0.0, 0.0)
    return t.nets


def page_blocks(gname):
    B = Builder(gname)
    anchors = [r for r in GROUPS[gname] if kind(r) == "anchor"]
    made = {}
    for r in sorted(anchors, key=lambda r: -len(PARTS[r]["pins"])):   # the big parts claim their nets' parts first
        made[r] = AnchorBlock(r, B)
    blocks = [made[r] for r in anchors]
    loose = []
    for r in B.free:                                              # parts on no IC pin: from their signal net
        if r in B.done:
            continue
        nets = [nt for nt in PARTS[r]["pins"].values() if nt is not None and nt not in POWER_NETS]
        if nets:
            loose.append(CellBlock(B.node(nets[0], root=True)))
    for gnd_too in (False, True):                                 # supply strips: from the rails, then ground's own
        for r in B.free:
            if r in B.done:
                continue
            nets = [nt for nt in PARTS[r]["pins"].values() if nt is not None]
            rails = [nt for nt in nets if not is_gnd(nt)]
            if rails or gnd_too:
                loose.append(CellBlock(B.node((rails or nets)[0], root=True)))
    left = [r for r in B.free if r not in B.done]
    if left:
        raise SystemExit(f"{gname}: parts not drawn: {left}")
    out = blocks + loose
    for n in FLAGGED:                                             # a PWR_FLAG sits beside the first block on its net
        if sorted(NET_GROUPS[n], key=list(GROUPS).index)[0] != gname:
            continue
        n0 = _pwr[0]
        at = next(i for i, b in enumerate(out) if not isinstance(b, FlagBlock) and n in block_nets(b))
        _pwr[0] = n0
        f = FlagBlock(n)
        f.keep = True
        out.insert(at + 1, f)
    return out


def pack(blocks, pw, ph):
    """Columns of blocks, top to bottom. Returns [(block, x, y)] or None when the paper is too small."""
    x0, y0, x1, y1 = 15.0, 26.0, pw - 15.0, ph - 12.0
    out, x, y, colw = [], x0, y0, 0.0
    for b in blocks:
        if b.h > y1 - y0 or b.w > x1 - x0:
            return None
        if y + b.h > y1 and y > y0:
            x, y, colw = x + colw + 2 * G, y0, 0.0
        out.append((b, x, y))
        y += b.h + G
        colw = max(colw, b.w)
    if x + colw > x1:
        return None
    for b, bx, by in out:                                         # keep clear of the title block (bottom right)
        if bx + b.w > pw - 125 and by + b.h > ph - 45:
            return None
    return out


def paginate(blocks):
    """[(paper, [(block, x, y)])]: as many blocks a page as MAX_PAPER holds; a block too big for it gets its own."""
    papers = PAPERS[:[p[0] for p in PAPERS].index(MAX_PAPER) + 1]
    pages, cur = [], []

    def close(lst):
        for paper, pw, ph in PAPERS:
            placed = pack(lst, pw, ph)
            if placed:
                return pages.append((paper, placed))
        raise SystemExit("a block does not fit A0")
    for b in blocks:
        if cur and not pack(cur + [b], papers[-1][1], papers[-1][2]):
            tail = []
            while b.keep and not tail or (tail and tail[0].keep and cur):
                tail.insert(0, cur.pop())
            if cur:
                close(cur)
            cur = tail
        cur.append(b)
    if cur:
        close(cur)
    return pages


def group_pages(gname):
    """Lay a group out; nets that end up on two of its pages become global labels, then lay it out again."""
    for _ in range(8):
        n0 = _pwr[0]
        pages = paginate(page_blocks(gname))
        seen, cross = {}, set()
        for i, (_, placed) in enumerate(pages):
            for b, _, _ in placed:
                for net in block_nets(b):
                    if net not in POWER_NETS and seen.setdefault(net, i) != i:
                        cross.add(net)
        _pwr[0] = n0
        if cross <= GLOBAL_NETS:
            return pages
        GLOBAL_NETS.update(cross)
    raise SystemExit(f"{gname}: page split did not settle")


def write_sheet(fname, sheet_uuid, paper, items, lib, comment, root=False, n_pages=1):
    sch = [S("kicad_sch"), [S("version"), 20250610], [S("generator"), "eeschema"], [S("generator_version"), "10.0"],
           [S("uuid"), sheet_uuid], [S("paper"), paper],
           [S("title_block"), [S("title"), BOARD["title"]], [S("date"), BOARD["date"]], [S("rev"), BOARD["rev"]],
            [S("company"), GS.company()], [S("comment"), 1, comment]],
           [S("lib_symbols")] + [[S("symbol"), k] + v[2:] for k, v in lib.items()],
           *items]
    if root:
        sch.append([S("sheet_instances"), [S("path"), "/", [S("page"), "1"]]])
    sch.append([S("embedded_fonts"), S("no")])
    with open(os.path.join(OUT, fname), "w", encoding="utf-8", newline="\n") as f:
        f.write(sexp.dump(sch) + "\n")


def build(only=None):
    GS.LOCAL = box_symbols()
    os.makedirs(OUT, exist_ok=True)
    lib = [S("kicad_symbol_lib"), [S("version"), 20251024], [S("generator"), "pcb_playbook"], [S("generator_version"), "1.0"],
           *GS.LOCAL.values()]
    with open(os.path.join(OUT, f"{PROJECT}.kicad_sym"), "w", encoding="utf-8", newline="\n") as f:
        f.write(sexp.dump(lib) + "\n")
    manifest = os.path.join(OUT, "sch_pages.json")
    if os.path.exists(manifest):                                  # pages of the last run (a group may need fewer now)
        for old in json.load(open(manifest, encoding="utf-8"))["pages"]:
            if os.path.exists(os.path.join(OUT, old)):
                os.remove(os.path.join(OUT, old))
    files = []
    root = Sheet("root", "/" + ROOT)
    root.text(BOARD["title"], 20, 22, size=3.0)
    root.text("\\n".join(BOARD["notes"]), 20, 262, size=1.3, just="left top")
    names = [n for n in GROUPS if not only or n in only]
    report, pno = [], 1
    for gname in names:
        pages = group_pages(gname)
        for k, (paper, placed) in enumerate(pages):
            pno += 1
            key = gname if len(pages) == 1 else f"{gname}_{k + 1}"
            title = TITLES.get(gname, gname) + ("" if len(pages) == 1 else f" ({k + 1} of {len(pages)})")
            su = uid("sheet", key)
            sh = Sheet(key, f"/{ROOT}/{su}")
            for b, x, y in placed:
                b.draw(sh, x, y)
            sh.text(title, 15, 20, size=3.0)
            fname = f"{PROJECT}_{key}.kicad_sch"
            write_sheet(fname, uid("file", key), paper, sh.items, sh.lib, title)
            files.append(fname)
            col, row = divmod(pno - 2, 24)
            sx_, sy = 20 + col * 130, 36 + row * 9.0
            root.items.append(
                [S("sheet"), [S("at"), sx_, sy], [S("size"), 30, 5.08], [S("exclude_from_sim"), S("no")],
                 [S("in_bom"), S("yes")], [S("on_board"), S("yes")], [S("dnp"), S("no")],
                 [S("stroke"), [S("width"), 0.1524], [S("type"), S("solid")]], [S("fill"), [S("color"), 0, 0, 0, 0.0]],
                 [S("uuid"), su],
                 [S("property"), "Sheetname", key, [S("at"), sx_ + 1, sy + 3.3, 0], font(justify="left bottom")],
                 [S("property"), "Sheetfile", fname, [S("at"), sx_ + 32, sy + 3.3, 0], font(justify="left bottom", hide=True)],
                 [S("instances"), [S("project"), PROJECT, [S("path"), "/" + ROOT, [S("page"), str(pno)]]]]])
            root.text(f"{pno}  {title}", sx_ + 33, sy + 3.3)
            report.append((key, paper, len(placed)))
    write_sheet(f"{PROJECT}.kicad_sch", ROOT, "A3", root.items, root.lib, "Contents", root=True)
    with open(manifest, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"style": "pages", "pages": files}, f, indent=1)
        f.write("\n")
    print(f"schematic: {len(files)} pages, parts {len(PARTS)}, groups {len(names)}, power symbols {_pwr[0]}")


if __name__ == "__main__":
    build(sys.argv[1:] or None)
