"""Gate B local links, laid before the power copper (the owner 2026-11-04: "Lets make the fanout and vias an early priority
to get correct"; "We cant get all the way to the last gate and find blockers that even a human cant fix").

cs_probe 184 x 86 route 4 left 12 short local links open at its converters, eFuses and charger (U18, U19, U10, U2: a
boot cap, a gate resistor, the eFuses' set and sense parts, the charger's REGN bias): gate B's power fan-out, patches
and pours had walled them in before any router saw them, and the route stage's A* found no way left. A person routes
these first, at the part, so here every short open pair of a signal net is laid now:
  - both ends on one copper side (L1 for top parts), LOCAL_LINKS max mm apart (Manhattan, default 6), at least one
    end on a part's pad;
  - by power_join's A* on that layer only (no via), at the net's class width (then 0.15, then 0.12 mm on a finer
    raster, then a window twice as wide for a detour no longer than length_cap), shortest first; an end on a
    fine-pitch IC pin starts with a straight lead out past the pin's tip (route_finish.pin_lead);
  - a pair still walled in by this tool's own earlier links gets them taken up (RIP_WINDOW round it), is laid, and
    they are laid again (on their layer, else through signal vias as below, after the others); when any of them no
    longer fits, all go back exactly as they were;
  - a pair no one layer holds is sunk (the owner 2026-11-04: "We need to sink these vias earlier"): the A* over its side
    and the inner signal layers (placement.stack() inner_signal; a fast net only on FAST_LAYERS; a supply rail by the
    layer check's name test only on the far outer layer, as the routers keep it, rule 9), through signal vias
    (board.SIGNAL_VIA) that keep out of other nets' power islands except deep inside, where a via leaves
    ISLAND_NECK_MM of copper all round it (gate B's island_necks), then, when that finds no way, anywhere in an island
    that gate B's neck rule still passes with the via's hole cut in it (via_necks; a via that would neck one is barred
    and the pair tried again), and off other pins' escape strips, each inner layer in its own direction (wrong way
    5x), within length_cap;
  - kept off every other IC signal pin's escape strip (escapes.py) unless that pin has a gate A fan-out via of its own
    or (after the class-width round) its own link laid;
  - kept out of the other nets' power link bands (power_links.bands: the zones gate B fills after its power copper,
    board.POWER_LINKS), a track on the band's layer and a via on any, by the zone's clearance (Bands);
  - each checked exactly (power_patch.exact_violations: class clearances + margin, holes, rule areas) and locked.
On a net the power gate solves or a power link, trunk or via array carries (gate_nets), only the dead-end legs (sense,
filter and bias parts): a pair between its power copper, or one closing a loop through thin copper, is held for gate
B's power tools (power_legs).
Not taken: GND and the ground nets, the power nets (power_patch.POWER: gate B's own tools), the plane and island nets,
the RF50 / SwitchNode / HighCurrent classes and the crystal nets (route_scripted), the cross class (the barrier pass),
board.LOCAL_SKIP_NETS (fnmatch). A pair that does not fit is listed and left to the routers.

board.py LOCAL_LINKS = True, or {"max": mm, "pad": mm}; a board without it is left untouched. Writes
gateB/local_links.json. Run with KiCad's python (pcb.py gate B, step local_links)."""
import fnmatch
import json
import os
import re
import sys
import tempfile

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import board_cfg as BC                       # noqa: E402
import bodies as BD                          # noqa: E402
from kio import load_board, save_board       # noqa: E402
import escapes                               # noqa: E402
import fanout_ic                             # noqa: E402
import netnames as NN                        # noqa: E402
import placement as PL                       # noqa: E402
import power_join as PJ                      # noqa: E402
import power_patch as PP                     # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
SKIP_CLASSES = ("RF50", "SwitchNode", "HighCurrent")
PCB = os.environ.get("PCB_FILE", PJ.PCB)      # PCB_FILE: a scratch copy (its .kicad_pro / .kicad_dru beside it)


def RAIL(net, _m=[]):
    """A supply rail by check_layer_rules' name test (1V1, CC_VDD, RP_ADC_AVDD, BN_VCC: classes that may use L3/L4 hold
    them, so route_fr and route_finish test the name and keep them on the outer layers). Its sunk link drops to the far
    outer layer only: cs_probe gate B run 13, 2026-11-05, 23 items of those four on L3/L4 failed the layer check."""
    if not _m:
        import check_layer_rules as CLR
        _m.append(CLR.supply_matcher(None, use_classes=False))
    return _m[0](net)


def cfg():
    c = BC.get("LOCAL_LINKS", False)
    if not c:
        return None
    out = dict(max=6.0, pad=2.0, gnd_first=True)
    if isinstance(c, dict):
        out.update(c)
    return out


def gnd_first():
    """True when this tool lays the GND pads' vias before the links (gnd_vias_first): board.LOCAL_LINKS on a pour-first
    board (board.GND_POUR_FIRST), unless LOCAL_LINKS {"gnd_first": False}. pcb.py's gate B power fan-out then lays no
    GND of its own (GND_FANOUT=none)."""
    c = cfg()
    return bool(c and c.get("gnd_first") and BC.get("GND_POUR_FIRST", False))


def gnd_vias_first(b):
    """Each GND pad's via by its role (gnd_roles: a power, RF or decap pad its own via beside the pad, a pad over 1 x 1
    mm its via in the pad, a fine-pitch pin its stub to the exposed pad, the rest to the pour), laid before the short
    links, as a person places a decap's GND via with the decap: fanout2's GND fan-out, GND pads only, round the gate A
    fan-out, the scripted nets and pre-links, keeping out of other rails' islands as gate B's power fan-out does.
    cs_probe 2026-11-05: the links laid first took the via room of 16 decap GND pads (sunk links' inner-layer tracks
    under the pads, L1 links round their pour pieces) and gate B's GND reach check left 10 of them with no way to
    ground. -> the fan-out's own line (vias, pads without room)."""
    import fanout2
    import gnd_roles as GR
    import power_stage as PS
    planes = {l for l in (PS.ST["power"], *PS.ST.get("rail_planes", {})) if l is not None}
    regions = {}
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.GetLayer() in planes and NN.bare(z.GetNetname()) != "GND":
            regions.setdefault(NN.bare(z.GetNetname()), []).append(z.Outline())
    only = {f"{fp.GetReference()}.{p.GetNumber()}" for fp in b.GetFootprints() for p in fp.Pads()
            if NN.bare(p.GetNetname()) == "GND"}
    fanout2.fanout(b, keepouts=PP.keepouts(b), regions=regions,
                   inside=lambda kx, ky: PS.inside_board(*PS.Bf(kx, ky), 0.6), only=only, gnd_roles=GR.classify(b))


def _paths():
    try:
        import power_paths as BP                # the board's scripts/power_paths.py, as power_gate.py reads it
        return [p for p in getattr(BP, "PATHS", []) if isinstance(p, dict) and p.get("net")]
    except ImportError:
        return []


def gate_nets():
    """The nets gate B's power copper carries and the power gate solves: every net of the board's power paths
    (scripts/power_paths.py PATHS) and of its power links, trunks and via arrays (board.POWER_LINKS, POWER_TRUNKS,
    POWER_LINK_ARRAYS), whatever their net class. Their short links are held to the dead-end legs (power_legs)."""
    out = {NN.bare(p["net"]) for p in _paths()}
    out |= {NN.bare(e[1]) for e in list(BC.get("POWER_LINKS", [])) + list(BC.get("POWER_TRUNKS", []))}
    out |= {NN.bare(v[0]) for v in BC.get("POWER_LINK_ARRAYS", {}).values()}
    return out


def power_pads(b, nets, bands):
    """{net: {(ref, pad number)}}: the pads of these nets that gate B's power copper joins: the power paths' sources
    and sinks ('*' every pad of the role on the net), the power links' and via arrays' anchor pads, and every pad of
    the net its own link band covers (the zone fills onto it)."""
    from design import ROLE
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
    out = {n: set() for n in nets}

    def add(net, role, num):
        net = NN.bare(net)
        fp = fps.get(ROLE.get(role, role))
        if net not in out or fp is None:
            return
        for q in fp.Pads():
            if NN.bare(q.GetNetname()) == net and (num == "*" or q.GetNumber() == num):
                out[net].add((fp.GetReference(), q.GetNumber()))
    for p in _paths():
        for role, num in p.get("src", []):
            add(p["net"], role, num)
        for _lab, terms, _a in p.get("sinks", []):
            for role, num in terms:
                add(p["net"], role, num)
    for e in list(BC.get("POWER_LINKS", [])) + list(BC.get("POWER_TRUNKS", [])):
        for a in e[3]:
            if isinstance(a, tuple) and isinstance(a[0], str):
                add(e[1], *a)
    for v in BC.get("POWER_LINK_ARRAYS", {}).values():
        add(v[0], *v[1])
    for l, bn, ps in bands.items:
        if bn not in out:
            continue
        for fp in b.GetFootprints():
            for q in fp.Pads():
                if NN.bare(q.GetNetname()) != bn or not q.IsOnLayer(l):
                    continue
                bb = q.GetBoundingBox()
                x0, y0, x1, y1 = bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()
                c = MM(0.02)
                pts = [q.GetPosition(), pcbnew.VECTOR2I(x0 + c, y0 + c), pcbnew.VECTOR2I(x1 - c, y0 + c),
                       pcbnew.VECTOR2I(x0 + c, y1 - c), pcbnew.VECTOR2I(x1 - c, y1 - c)]
                if any(ps.Contains(pt) for pt in pts):
                    out[bn].add((fp.GetReference(), q.GetNumber()))
    return out


def power_legs(b, prs, bands):
    """A power-gate net's short pairs kept to its dead-end legs: a pin's sense, filter or bias part (an eFuse's drain
    sense divider, an INA226's VBUS pin) carries no path current, so a thin link to it is safe, and route 4 had left
    such legs walled in. A pair both of whose ends gate B's power copper joins (power_pads, or an island holding one:
    a pre-link's via, an array via, a point in the net's own band) is held for that copper, and so is a pair that
    would give a leg a second way to it (a loop through thin copper): cs_probe gate B run 15, 2026-11-05, laid 67
    links on 11 bench supply nets in no power class, and the power gate failed BN_CS on one of them, between the
    FETs and the sense resistor (0.89 A in 0.15 mm x 11.4 mm, +24 degC; IPC check 5). -> (pairs kept, pairs held)."""
    gate = gate_nets()
    if not gate or not any(item[1] in gate for item in prs):
        return prs, []
    pw = power_pads(b, gate, bands)
    own = {}
    for l, bn, ps in bands.items:
        own.setdefault(bn, []).append((l, ps))
    arrays = []
    try:
        import power_links as PLK
        if os.path.exists(PLK.REC):
            arrays = [(TO(x), TO(y)) for v in json.load(open(PLK.REC)).values() if isinstance(v, list) for x, y in v]
    except ImportError:
        pass
    pad_re = re.compile(r"Pad (\S+) \[[^\]]*\] of (\S+) ")

    def in_band(net, x, y, layers=None):
        pt = pcbnew.VECTOR2I(MM(x), MM(y))
        return any(ps.Contains(pt) for l, ps in own.get(net, ()) if layers is None or l in layers)

    def key(net, e, other):
        """'P' for an end on (or an island holding) the power copper, else a key for its island."""
        isl = island_targets(b, net, e, other, limit=10 ** 6)
        lays = PJ.desc_layers(e[2])
        lays = None if lays == "all" else lays
        pads = []
        for x, y, d in isl:
            m = pad_re.match(d)
            if m:
                if (m.group(2), m.group(1)) in pw.get(net, ()):
                    return "P"
                pads.append(d)
            elif d.startswith("Via") and any(abs(x - ax) < 0.01 and abs(y - ay) < 0.01 for ax, ay in arrays):
                return "P"
            if in_band(net, x, y, None if d.startswith("Via") else lays):
                return "P"
        return min(pads) if pads else (round(e[0], 2), round(e[1], 2))
    parent = {}

    def find(k):
        while parent.get(k, k) != k:
            k = parent[k]
        return k
    kept, held = [], []
    for item in prs:
        net = item[1]
        if net not in gate:
            kept.append(item)
            continue
        ra, rc = find((net, key(net, item[2], item[3]))), find((net, key(net, item[3], item[2])))
        if ra == rc:
            held.append(item)
            continue
        parent[ra] = rc
        kept.append(item)
    return kept, held


class Bands:
    """The other nets' power link bands as A* obstacles (power_links.bands: the outlines its zones step fills at the end
    of gate B's power copper). A link's copper keeps the zone's clearance off a band (a track on the band's layer, a
    via on any layer), so the zone later fills whole round it: run 15's links cut J3's PT_VIN band (PT_CC2) and the
    charger's VBUS_OWN band (REGN), and the power gate failed those paths on vias carrying 1.7-2.1 A. The link's own
    pins' escape channels stay open: the zone leaves them out already (power_links.band)."""

    def __init__(self, b):
        try:
            import power_links as PLK
            self.items, self.clr, self.gap = PLK.bands(b), PLK.ZONE_CLR, PLK.ESC_GAP
        except ImportError:
            self.items, self.clr, self.gap = [], 0.2, 0.2
        self.esc = escapes.escape_boxes(b) if self.items else []
        self._c = {}

    def _pts(self, q):
        return [[(TO(q.Outline(j).CPoint(i).x), TO(q.Outline(j).CPoint(i).y)) for i in range(q.Outline(j).PointCount())]
                for j in range(q.OutlineCount())]

    def _grown(self, k, grow):
        key = (k, round(grow, 3))
        if key not in self._c:
            q = pcbnew.SHAPE_POLY_SET(self.items[k][2])
            q.Inflate(MM(grow), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.005))
            bb = q.BBox()
            self._c[key] = (q, (TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())), self._pts(q))
        return self._c[key]

    def _shapes(self, k, net, grow):
        """Band k grown by `grow`, less net's own escape channels on the band's layer (the zone leaves them out, with
        its ESC_GAP), as point lists."""
        q, (x0, y0, x1, y1), pts = self._grown(k, grow)
        g, layer = self.gap, self.items[k][0]
        own = [e for e in self.esc if e[4] == net and layer in e[5]
               and e[0] - g < x1 and e[2] + g > x0 and e[1] - g < y1 and e[3] + g > y0]
        if not own:
            return pts
        q = pcbnew.SHAPE_POLY_SET(q)
        for ex0, ey0, ex1, ey1, _n, _l in own:
            r = pcbnew.SHAPE_POLY_SET()
            r.NewOutline()
            for x, y in ((ex0 - g, ey0 - g), (ex1 + g, ey0 - g), (ex1 + g, ey1 + g), (ex0 - g, ey1 + g)):
                r.Append(MM(x), MM(y))
            q.BooleanSubtract(r)
        return self._pts(q)

    def grow(self, net, bn, half):
        return half + max(self.clr, PP.pair_clearance(net, bn)) + PP.MARGIN

    def tracks(self, net, layers, half):
        """[(layer, band net, ('poly', pts))] for power_join.EXTRA: copper of net, half its width, on these layers."""
        return [(l, bn, ("poly", pts)) for k, (l, bn, _ps) in enumerate(self.items) if bn != net and l in layers
                for pts in self._shapes(k, net, self.grow(net, bn, half))]

    def vias(self, net, half):
        """[(band net, ('poly', pts))] for power_join.EXTRA_VB: a via of net, radius half, through every band."""
        return [(bn, ("poly", pts)) for k, (_l, bn, _ps) in enumerate(self.items) if bn != net
                for pts in self._shapes(k, net, self.grow(net, bn, half))]


def nets_to_link(b):
    """The bare signal nets local links may take (module docstring)."""
    try:
        import route_fr as RF
        plane = {NN.bare(n) for n in RF.PLANE_NETS}
    except Exception:
        plane = {"GND"}
    rules = fanout_ic.net_rules()
    cross = {c for c, _mm in PP.rules().get("cross", [])}
    skip = {"GND"} | {NN.bare(n) for n in BC.get("GROUND_NETS", ())} | {NN.bare(n) for n in PP.POWER} | plane
    skip |= {NN.bare(n) for n in BC.get("SCRIPTED_XTAL", ())} | {NN.bare(n) for n in BC.get("ISLAND_NETS", ())}
    pats = list(BC.get("LOCAL_SKIP_NETS", ()))
    out = set()
    for ni in b.GetNetsByName().values():
        n = NN.bare(ni.GetNetname())
        if not n or n.startswith("unconnected-") or n in skip or any(fnmatch.fnmatch(n, p) for p in pats):
            continue
        cls = rules.get(n, ("",))[0]
        if cls in SKIP_CLASSES or cls in cross:
            continue
        out.add(n)
    return out


def side_of(desc):
    """The one outer copper layer of a DRC item, "any" (a via or through-hole pad), "inner" (an inner layer's copper:
    only a via reaches it) or None. power_join.LNAME must hold the board's layer names (main fills it): unfilled,
    desc_layers reads every inner-layer item as F.Cu."""
    if desc.startswith("Via") or "PTH" in desc or "TH pad" in desc:
        return "any"
    ls = PJ.desc_layers(desc)
    if ls == "all":
        return "any"
    if len(ls) == 1 and not (set(ls) & {pcbnew.F_Cu, pcbnew.B_Cu}):
        return "inner"
    ls = set(ls) & {pcbnew.F_Cu, pcbnew.B_Cu}
    return next(iter(ls)) if len(ls) == 1 else None


def unconnected(nets):
    """Every unconnected item of `nets`: kicad-cli lists at most 499 (a gate B board's ~300 open signal nets carry far
    more), so a capped group is split in half and asked again until each answer is complete."""
    tmp = tempfile.mkdtemp(prefix="local_links_")
    out, todo = [], [sorted(nets)[i:i + 60] for i in range(0, len(nets), 60)]
    while todo:
        grp = todo.pop()
        items = PP.drc_nets(PCB, grp, os.path.join(tmp, "drc.json")).get("unconnected_items", [])
        if len(items) >= 499 and len(grp) > 1:
            todo += [grp[:len(grp) // 2], grp[len(grp) // 2:]]
            continue
        out += items
    return out


def own_copper(b):
    """net -> (its tracks as (layer, (x0, y0), (x1, y1)), its via centres), for snap_end."""
    own = {}
    for t in b.GetTracks():
        n = NN.bare(t.GetNetname())
        segs, vias = own.setdefault(n, ([], []))
        if t.GetClass() == "PCB_VIA":
            vias.append((TO(t.GetPosition().x), TO(t.GetPosition().y)))
        elif t.GetClass() == "PCB_TRACK":
            segs.append((t.GetLayer(), (TO(t.GetStart().x), TO(t.GetStart().y)), (TO(t.GetEnd().x), TO(t.GetEnd().y))))
    return own


def snap_end(b, net, e, other, own, tol=0.002):
    """A DRC item on a track is placed at the track's start (PCB_TRACK.GetPosition()): for a fan-out stub that is the
    pin it leaves, inside the pin row, where no A* gets in or out (2026-11-04: 8 of cs_probe's 13 links left over were
    stubs aimed at their pin, their via 0.7 to 1.3 mm out in the clear). -> the end, on its layer, of that track's own
    copper (along its joints) nearest `other`: a via there becomes a "Via" end (any layer), else the track's point."""
    if not e[2].startswith("Track"):
        return e
    ls = PJ.desc_layers(e[2])
    if ls == "all" or len(ls) != 1:
        return e
    lay = next(iter(ls))
    segs, vias = own.get(net, ([], []))
    segs = [(p, q) for l, p, q in segs if l == lay]
    near = lambda p, q: abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol
    seen, todo = [], [(e[0], e[1])]
    while todo and len(seen) < 200:
        pt = todo.pop()
        if any(near(pt, s) for s in seen):
            continue
        seen.append(pt)
        for p, q in segs:
            if near(p, pt):
                todo.append(q)
            elif near(q, pt):
                todo.append(p)
    d = lambda p: abs(p[0] - other[0]) + abs(p[1] - other[1])
    best = min(seen, key=d)
    if d(best) >= d((e[0], e[1])) - 1e-6:
        return e
    if any(near(best, v) for v in vias):
        return (best[0], best[1], f"Via [{net}] at the far end of {e[2]}")
    return (best[0], best[1], e[2])


def island_targets(b, net, e, other, limit=3, tol=0.002):
    """End e and up to `limit` other points of e's own copper island on its layer (through its tracks and pads), nearest
    `other` first: pads, vias and track ends a link may aim at instead (cs_probe 2026-11-04: BOOT2's C82 pad sat inside
    SW2's wrap, while its boot diode D10's pad, the same island, stood in the clear). A via end, any layer: e alone."""
    ls = PJ.desc_layers(e[2])
    if ls == "all" or len(ls) != 1:
        return [e]
    lay = next(iter(ls))
    segs, vias, pads = [], [], []
    for t in b.GetTracks():
        if NN.bare(t.GetNetname()) != net:
            continue
        if t.GetClass() == "PCB_VIA":
            vias.append((TO(t.GetPosition().x), TO(t.GetPosition().y)))
        elif t.GetClass() == "PCB_TRACK" and t.GetLayer() == lay:
            segs.append(((TO(t.GetStart().x), TO(t.GetStart().y)), (TO(t.GetEnd().x), TO(t.GetEnd().y))))
    lname = b.GetLayerName(lay)
    for fp in b.GetFootprints():
        for q in fp.Pads():
            if NN.bare(q.GetNetname()) == net and q.IsOnLayer(lay):
                bb = q.GetBoundingBox()
                pads.append(dict(x=TO(q.GetPosition().x), y=TO(q.GetPosition().y), box=(TO(bb.GetLeft()), TO(bb.GetTop()),
                            TO(bb.GetRight()), TO(bb.GetBottom())),
                            desc=f"Pad {q.GetNumber()} [{q.GetNetname()}] of {fp.GetReference()} on {lname}"))
    inside = lambda pt, pd: (pd["box"][0] - tol <= pt[0] <= pd["box"][2] + tol and pd["box"][1] - tol <= pt[1] <= pd["box"][3] + tol)
    near = lambda p, q: abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol
    seen, got_pads, todo = [], [], [(e[0], e[1])]
    while todo and len(seen) < 400:
        pt = todo.pop()
        if any(near(pt, s_) for s_ in seen):
            continue
        seen.append(pt)
        for p_, q_ in segs:
            if near(p_, pt):
                todo.append(q_)
            elif near(q_, pt):
                todo.append(p_)
        for i, pd in enumerate(pads):
            if i not in got_pads and inside(pt, pd):
                got_pads.append(i)
                todo.append((pd["x"], pd["y"]))
                todo += [p_ for p_, q_ in segs if inside(p_, pd)] + [q_ for p_, q_ in segs if inside(q_, pd)]
    cands = [(pads[i]["x"], pads[i]["y"], pads[i]["desc"]) for i in got_pads]
    cands += [(v[0], v[1], f"Via [{net}] on {lname}") for v in vias if any(near(v, s_) for s_ in seen)]
    cands += [(s_[0], s_[1], f"Track [{net}] on {lname}") for s_ in seen
              if not any(inside(s_, pads[i]) for i in got_pads) and not any(near(v, s_) for v in vias)]
    d = lambda c_: abs(c_[0] - other[0]) + abs(c_[1] - other[1])
    cands = [c_ for c_ in sorted(cands, key=d) if not near(c_, e)]
    return [e] + cands[:limit]


def pairs(b, nets, cmax):
    out = []
    own = own_copper(b)
    for u in unconnected(nets):
        its = u["items"]
        if len(its) != 2:
            continue
        m = re.search(r"\[([^\]]*)\]", its[0]["description"])
        net = NN.bare(m.group(1)) if m else ""
        if net not in nets:
            continue
        a, c = [(i["pos"]["x"], i["pos"]["y"], i["description"]) for i in its]
        if not (a[2].startswith("Pad") or c[2].startswith("Pad")) or "Zone" in a[2] or "Zone" in c[2]:
            continue
        a, c = snap_end(b, net, a, c, own), snap_end(b, net, c, a, own)
        if abs(a[0] - c[0]) + abs(a[1] - c[1]) > cmax:
            continue
        sa, sc = side_of(a[2]), side_of(c[2])
        if sa is None or sc is None or (sa == "inner" and sc == "inner"):
            continue
        via_only = "inner" in (sa, sc)                # one end on an inner layer: only the via phase can reach it
        outer = [s for s in (sa, sc) if s not in ("any", "inner")]
        side = outer[0] if outer else pcbnew.F_Cu
        if any(s != side for s in outer):
            continue                                  # ends on opposite sides: a via, the router's
        out.append((abs(a[0] - c[0]) + abs(a[1] - c[1]), net, a, c, side, via_only))
    return sorted(out, key=lambda t: t[0])


def ic_pads(b):
    """[(ref, pad number, (x0, y0, x1, y1) mm)] of every pad of a part with 5 or more pads."""
    out = []
    for fp in b.GetFootprints():
        if len(list(fp.Pads())) < 5:
            continue
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            out.append((fp.GetReference(), p.GetNumber(), (TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()),
                                                          TO(bb.GetBottom()))))
    return out


def fanned_pins(b, pads):
    """(ref, pad number) of every IC pin a gate A fan-out stub starts on: its escape strip is not needed."""
    ends = []
    for t in b.GetTracks():
        if t.GetClass() == "PCB_TRACK" and fanout_ic.in_group(t):
            ends += [(TO(t.GetStart().x), TO(t.GetStart().y)), (TO(t.GetEnd().x), TO(t.GetEnd().y))]
    out = set()
    for ref, num, (x0, y0, x1, y1) in pads:
        if any(x0 - 1e-3 <= x <= x1 + 1e-3 and y0 - 1e-3 <= y <= y1 + 1e-3 for x, y in ends):
            out.add((ref, num))
    return out


def strip_owners(boxes, pads):
    """{escape strip (x0, y0, x1, y1, net): (ref, pad number)}: escapes.escape_boxes starts each strip at one edge of
    its pad, as wide as it."""
    owner = {}
    by_edge = {}
    for ref, num, (x0, y0, x1, y1) in pads:
        for key in (("h", round(x1, 4), round(y0, 4), round(y1, 4)), ("h", round(x0, 4), round(y0, 4), round(y1, 4)),
                    ("v", round(y1, 4), round(x0, 4), round(x1, 4)), ("v", round(y0, 4), round(x0, 4), round(x1, 4))):
            by_edge.setdefault(key, (ref, num))
    for bx in boxes:
        x0, y0, x1, y1 = bx[:4]
        for key in (("h", round(x0, 4), round(y0, 4), round(y1, 4)), ("h", round(x1, 4), round(y0, 4), round(y1, 4)),
                    ("v", round(y0, 4), round(x0, 4), round(x1, 4)), ("v", round(y1, 4), round(x0, 4), round(x1, 4))):
            if key in by_edge:
                owner[tuple(bx[:5])] = by_edge[key]
                break
    return owner


def escaped(b, owner):
    """(ref, pad number) of the escape-strip owners that now have a track of their own net out of the pad: a pin whose
    way out is laid needs its strip no longer (on cs_probe U2.10's via spot sat in its two neighbours' strips, both
    neighbours already linked)."""
    want = set(owner.values())
    ends = {}
    for t in b.GetTracks():
        if t.GetClass() == "PCB_TRACK":
            ends.setdefault((NN.bare(t.GetNetname()), t.GetLayer()), []).extend([t.GetStart(), t.GetEnd()])
    out = set()
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        for p in fp.Pads():
            k = (ref, p.GetNumber())
            if k not in want:
                continue
            n = NN.bare(p.GetNetname())
            if any(p.HitTest(e) for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l) for e in ends.get((n, l), ())):
                out.add(k)
    return out


ROUNDS = ((None, 0.05, 1.0), (0.15, 0.05, 1.0), (0.12, 0.025, 1.0), (0.12, 0.025, 2.0))
# (width: None = the class width (0.15 mm at least), A* step mm, window x board pad): the last round searches twice as
# far round the pair (a detour round a wall of other pads) and keeps the link only within LENGTH_CAP of its distance
RIP_WINDOW = 1.5        # mm round a pair that failed: this tool's own links there are taken up and laid again after it
RIP_MAX = 6             # links taken up for one pair at most
NECK_TRIES = 4          # via phase, checked mode: tries per width once a via would neck an island (via_necks)
NECK_BAN = 0.5          # mm beyond a via that necked an island: barred for the next try


def length_cap(d):
    return max(3.0 * d, d + 4.0)


def geo(t):
    """A track's exact geometry, to lay it again after a rip-up that did not work out."""
    return (t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetWidth(), t.GetLayer())


def key(t):
    if t.GetClass() == "PCB_VIA":
        return ("via", t.GetPosition().x, t.GetPosition().y)
    return (t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetLayer())


class Layer:
    """Lays one short pair on its side at a round's settings (module docstring)."""

    def __init__(self, b, c, keep, boxes, ic_refs):
        self.b, self.c, self.keep, self.boxes, self.ic_refs = b, c, keep, boxes, ic_refs
        self.rules = fanout_ic.net_rules()
        self.cores = BD.cores(b) if BD.enabled() else []     # board.NO_UNDER_BODY: IC bodies (bodies.py)
        self.new_vias = []                      # (x, y, r) mm of the vias laid here: the islands' fill has no hole for them yet
        self.bands = Bands(b)                   # the other nets' coming power link zones (Bands)

    def lay(self, item, rnd):
        """-> the pair's new tracks (locked), or None (nothing left on the board)."""
        import route_finish as RFN
        b = self.b
        _d, net, a, cc, side = item[:5]
        if item[5]:
            return None                         # an inner-layer end: the via phase's
        wfix, step, padx = ROUNDS[rnd]
        if self.rules.get(net, ("",))[0] in ("USB90", "HighSpeed"):
            if wfix is not None:
                return None                     # an impedance line goes at its class width only
            w = PP.class_width(net)
        else:
            w = max(0.15, PP.class_width(net)) if wfix is None else wfix
        before = {key(t) for t in b.GetTracks() if NN.bare(t.GetNetname()) == net}
        PJ.W, PJ.CLR, PJ.LAYERS, PJ.VIA_COST = w, 0.13, (side,), 1e9
        PJ.STEP, PJ.GRID_MARGIN, PJ.PAD = step, 1.0, self.c["pad"] * padx
        PJ.EXTRA = [(l, bx[4], ("rect", bx[0], bx[1], bx[2], bx[3], w / 2 + PP.pair_clearance(net, bx[4]) + PP.MARGIN))
                    for bx in self.boxes if bx[4] != net for l in bx[5]] + \
            BD.extra(self.cores, net, (side,), w / 2 + 0.01) + \
            self.bands.tracks(net, (side,), w / 2)                   # no copper under an IC's body (bodies.py), none in a band
        PJ.EXTRA_VB = []
        done = False
        for ex in RFN.ESC_EXITS:
            (a2, la, wa), (c2, lc, wc) = RFN.pin_lead(b, self.ic_refs, a, ex), RFN.pin_lead(b, self.ic_refs, cc, ex)
            if not (la or lc):
                break
            if PJ.join(b, net, a2, c2, self.keep, lead_a=la, lead_c=lc, lead_w=min(x for x in (wa, wc, w) if x)):
                done = True
                break
        if not done:
            done = PJ.join(b, net, a, cc, self.keep)
        if not done:
            return None
        new = [t for t in b.GetTracks() if NN.bare(t.GetNetname()) == net and key(t) not in before]
        d = abs(a[0] - cc[0]) + abs(a[1] - cc[1])
        run = sum(TO(t.GetLength()) for t in new if t.GetClass() == "PCB_TRACK")
        if run > length_cap(d):
            for t in new:
                b.Delete(t)
            return None
        for t in new:
            t.SetLocked(True)
        return new

    def lay_via(self, item, inner, via):
        """A pair no one layer holds, through signal vias over the inner signal layers -> its new tracks and vias
        (locked), or None."""
        import route_finish as RFN
        b = self.b
        _d, net, a, cc, side = item[:5]
        lays = (side,) + tuple(inner)
        if RAIL(net):
            # a supply rail never on an inner signal layer (rule 9): down to the other outer layer and back up
            lays = (side,) + tuple(l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if l != side)
        fast = self.rules.get(net, ("",))[0] in ("USB90", "HighSpeed")
        if fast:
            fl = {PP.stack()["canon"][n] for n in getattr(PP.PL, "FAST_LAYERS", ())}
            lays = tuple(l for l in lays if not fl or l in fl)
            tries = ((PP.class_width(net), 0.05),)
        else:
            tries = ((max(0.15, PP.class_width(net)), 0.05), (0.12, 0.025))
        if len(lays) < 2:
            return None
        before = {key(t) for t in b.GetTracks() if NN.bare(t.GetNetname()) == net}
        # the pair's own ends first, then other points of either end's copper island (a pad walled in where its
        # island's other pad is not)
        ends = [(a, cc)] + [(a, c2) for c2 in island_targets(b, net, cc, a)[1:]] + \
               [(a2, cc) for a2 in island_targets(b, net, a, cc)[1:]]
        used = None
        saved_dirf = dict(PJ.DIRF)
        PJ.DIRF.clear()
        for name, d in PP.stack().get("direction", {}).items():
            lid = PP.stack()["canon"].get(name)
            if lid is not None:
                PJ.DIRF[lid] = {"h": 1.0, "v": 5.0, "d": 3.0} if d == "horizontal" else {"h": 5.0, "v": 1.0, "d": 3.0}

        def attempt():
            for ea, ec in ends:
                for ex in RFN.ESC_EXITS:
                    (a2, la, wa), (c2, lc, wc) = RFN.pin_lead(b, self.ic_refs, ea, ex), RFN.pin_lead(b, self.ic_refs, ec, ex)
                    if not (la or lc):
                        break
                    if PJ.join(b, net, a2, c2, self.keep, lead_a=la, lead_c=lc, lead_w=min(x for x in (wa, wc, w) if x)):
                        return ea, ec
                if PJ.join(b, net, ea, ec, self.keep):
                    return ea, ec
            return None

        def laid():
            return [t for t in b.GetTracks() if NN.bare(t.GetNetname()) == net and key(t) not in before]

        try:
            # vias deep inside other nets' islands first (island_keep), then anywhere the real neck check passes
            # (via_necks): a via there that would neck an island is barred and the pair tried again, NECK_TRIES times
            for checked in (False, True):
                bans = []
                for w, step in tries:
                    PJ.W, PJ.CLR, PJ.LAYERS, PJ.VIA_COST = w, 0.13, lays, 30
                    PJ.VIA_D, PJ.VIA_DRILL = via
                    PJ.STEP, PJ.GRID_MARGIN, PJ.PAD = step, 1.0, self.c["pad"] * 2
                    PJ.EXTRA = [(l, bx[4], ("rect", bx[0], bx[1], bx[2], bx[3],
                                            w / 2 + PP.pair_clearance(net, bx[4]) + PP.MARGIN))
                                for bx in self.boxes if bx[4] != net for l in bx[5]] + \
                        BD.extra(self.cores, net, lays, w / 2 + 0.01) + self.bands.tracks(net, lays, w / 2)
                    boxes_vb = [(bx[4], ("rect", bx[0], bx[1], bx[2], bx[3],
                                         via[0] / 2 + PP.pair_clearance(net, bx[4]) + PP.MARGIN))
                                for bx in self.boxes if bx[4] != net] + BD.extra_vb(self.cores, net, via[0] / 2 + 0.01) + \
                        self.bands.vias(net, via[0] / 2)
                    for _k in range(NECK_TRIES if checked else 1):
                        PJ.EXTRA_VB = ([] if checked else island_keep(b, net, via[0] / 2, self.new_vias)) + boxes_vb + bans
                        used = attempt()
                        if not used or not checked:
                            break
                        vs = [(TO(t.GetPosition().x), TO(t.GetPosition().y), TO(t.GetWidth(pcbnew.F_Cu)) / 2)
                              for t in laid() if t.GetClass() == "PCB_VIA"]
                        bad = via_necks(b, net, vs, self.new_vias)
                        if not bad:
                            break
                        for t in laid():
                            b.Delete(t)
                        bans += [(None, ("disc", x, y, r + NECK_BAN)) for _n, mine, _w in bad for x, y, r in mine]
                        used = None
                    if used:
                        break
                if used:
                    break
        finally:
            PJ.DIRF.clear()
            PJ.DIRF.update(saved_dirf)
            PJ.EXTRA_VB = []
        if not used:
            return None
        new = laid()
        d = abs(used[0][0] - used[1][0]) + abs(used[0][1] - used[1][1])
        run = sum(TO(t.GetLength()) for t in new if t.GetClass() == "PCB_TRACK")
        if run > length_cap(d):
            for t in new:
                b.Delete(t)
            return None
        for t in new:
            t.SetLocked(True)
        self.new_vias += [(TO(t.GetPosition().x), TO(t.GetPosition().y), TO(t.GetWidth(pcbnew.F_Cu)) / 2)
                          for t in new if t.GetClass() == "PCB_VIA"]
        return new

    def first(self, item, rounds=range(len(ROUNDS))):
        for rnd in rounds:
            got = self.lay(item, rnd)
            if got:
                return got, rnd
        return None, None

    def again(self, saved):
        """Lay a taken-up link's exact tracks back."""
        b = self.b
        out = []
        ni = NN.find(b, saved["net"])
        for sx, sy, ex, ey, w, lay in saved["geo"]:
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(sx, sy))
            t.SetEnd(pcbnew.VECTOR2I(ex, ey))
            t.SetWidth(w)
            t.SetLayer(lay)
            t.SetNet(ni)
            t.SetLocked(True)
            b.Add(t)
            out.append(t)
        for x, y, w, d in saved.get("vgeo", ()):     # a link the via phase laid (a rip-up's fallback)
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(pcbnew.VECTOR2I(x, y))
            v.SetWidth(w)
            v.SetDrill(d)
            v.SetNet(ni)
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetLocked(True)
            b.Add(v)
            out.append(v)
        return out


def _disc(x, y, r, k=16):
    """A closed k-gon round (x, y), radius r (internal units). (Its own SHAPE_LINE_CHAIN: a SHAPE_POLY_SET's
    Outline(0) is a reference into that set, freed with it, and AddOutline then read freed memory: a segfault.)"""
    import math
    c = pcbnew.SHAPE_LINE_CHAIN()
    for q in range(k):
        a = 2 * math.pi * q / k
        c.Append(int(x + r * math.cos(a)), int(y + r * math.sin(a)))
    c.SetClosed(True)
    return c


def island_keep(b, net, half, new_vias=()):
    """Via obstacles for a link of `net` in other nets' power islands on the power layer (placement.stack() power; not
    its background fill): where a via would neck the island (gate B's island_necks; docs/02 section 33), i.e. the
    island's edge band and a band round every hole in it (other nets' vias and through-hole pads, and `new_vias`, the
    ones this tool laid since the last fill), each as wide as the via's clearance ring plus board.ISLAND_NECK_MM and
    0.1 mm. A via deeper in leaves that much copper all round it and necks nothing. (Until 2026-11-04 the whole
    island was barred: on cs_probe the charger's BATSNS pin and the bench supply's VT_EN resistor sat over the VBAT
    and VT_BB islands with no other way out.)"""
    import island_necks as INK
    import zone_clear as ZC
    st = PP.stack()
    pl, bg = st.get("power"), NN.bare(st.get("power_fill") or "")
    out = []
    if pl is None:
        return out
    ring = ZC.CLR + half
    deep = ring + float(BC.get("ISLAND_NECK_MM", INK.NECK_MM)) + 0.1
    holes = [(t.GetPosition().x, t.GetPosition().y, t.GetWidth(pl) / 2, NN.bare(t.GetNetname()))
             for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    holes += [(p.GetPosition().x, p.GetPosition().y, max(p.GetSize(pl).x, p.GetSize(pl).y) / 2, NN.bare(p.GetNetname()))
              for fp in b.GetFootprints() for p in fp.Pads() if p.HasHole()]
    holes += [(MM(x), MM(y), MM(r), None) for x, y, r in new_vias]
    for z in b.Zones():
        n = NN.bare(z.GetNetname())
        if z.GetIsRuleArea() or not n or n in (NN.bare(net), bg, "GND") or not z.IsOnLayer(pl):
            continue
        g = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(pl))
        if g.OutlineCount() == 0:
            g = pcbnew.SHAPE_POLY_SET(z.Outline())
        g.Unfracture()
        bb = g.BBox()
        cut = pcbnew.SHAPE_POLY_SET()
        for hx, hy, hr, hn in holes:
            if hn == n or not (bb.GetLeft() - hr <= hx <= bb.GetRight() + hr and bb.GetTop() - hr <= hy <= bb.GetBottom() + hr):
                continue
            cut.AddOutline(_disc(hx, hy, hr + MM(ZC.CLR)))
        if cut.OutlineCount():
            cut.Simplify()
            g.BooleanSubtract(cut)
        core = pcbnew.SHAPE_POLY_SET(g)
        core.Deflate(MM(deep), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
        g.Inflate(MM(ring), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
        if core.OutlineCount():
            g.BooleanSubtract(core)
        g.Fracture()
        for i in range(g.OutlineCount()):
            o = g.Outline(i)
            out.append((n, ("poly", [(TO(o.CPoint(k).x), TO(o.CPoint(k).y)) for k in range(o.PointCount())])))
    return out


def via_necks(b, net, vias, new_vias=(), items_only=False):
    """Gate B's island_necks rule, run on the vias a link of `net` would lay: [(island net, [(x, y, r) of those vias
    in it], neck mm)] for every other net's power island they would neck. The island's fill (its outline when not
    filled yet) opens a hole round each via (its radius plus the larger of the zone clearance and the pair's
    clearance) and round `new_vias` (laid earlier, no hole in the fill yet); the island's own vias and through-hole
    pads are then grouped by its erosion at each width island_necks tries (0.10 mm up to board.ISLAND_NECK_MM): a
    via that splits them at a width where the island held without it necks it. (cs_probe 2026-11-04: the charger's
    BATSNS pin is walled in over the 3.6 mm VBAT strip, 0.6 mm from its edge; a via there leaves the strip 2.6 mm of
    copper below it and necks nothing, but island_keep's band, an edge band of 1.5 mm, barred it.)
    items_only: the gate's own test alone (the island's items split), for the routing stage, where every item of the
    island is laid: an eroded sliver with none of them (a via near the island's edge) necks nothing that carries
    current (gnd_pour.via_tie, gnd_ripup)."""
    import island_necks as INK
    import zone_clear as ZC
    st = PP.stack()
    pl = st.get("power")
    if pl is None or not vias:
        return []
    limit = float(BC.get("ISLAND_NECK_MM", INK.NECK_MM))
    skip = {"GND", NN.bare(net), NN.bare(st.get("power_fill") or "")} | {NN.bare(n) for n in BC.get("ISLAND_NECK_SKIP", ())}
    allit = None
    out = []
    for z in b.Zones():
        n = NN.bare(z.GetNetname())
        if z.GetIsRuleArea() or not n or n in skip or not z.IsOnLayer(pl):
            continue
        fp = z.GetFilledPolysList(pl)
        if fp.OutlineCount() == 0:
            fp = z.Outline()
        # the zone's own clearance counts too: the fill clears it round a via (cs_probe's L5 islands 0.25 mm, over
        # ZC.CLR's 0.2; route 22's R194.2 join passed here at 0.2 and island_necks then measured the VIO island 0.95 mm)
        lc = z.GetLocalClearance()
        lc = lc if isinstance(lc, int) else (lc.value() if lc is not None and hasattr(lc, "value") else 0)
        clr = max(ZC.CLR, PP.pair_clearance(net, n), pcbnew.ToMM(lc or 0))
        for i in range(fp.OutlineCount()):
            piece = pcbnew.SHAPE_POLY_SET()
            piece.AddOutline(fp.Outline(i))
            for h in range(fp.HoleCount(i)):
                piece.AddHole(fp.Hole(i, h))
            mine = [(x, y, r) for x, y, r in vias if piece.Collide(pcbnew.VECTOR2I(MM(x), MM(y)), MM(r + clr))]
            if not mine:
                continue
            if allit is None:
                allit = INK.items_of(b, pl)
            own = [it for it in allit if it["net"] == n and piece.Collide(it["pos"], MM(it["r"]))]
            base = pcbnew.SHAPE_POLY_SET(piece)
            prev = pcbnew.SHAPE_POLY_SET()
            for x, y, r in new_vias:
                if piece.Collide(pcbnew.VECTOR2I(MM(x), MM(y)), MM(r + clr)):
                    prev.AddOutline(_disc(MM(x), MM(y), MM(r + clr)))
            if prev.OutlineCount():
                prev.Simplify()
                base.BooleanSubtract(prev)
            test = pcbnew.SHAPE_POLY_SET(base)
            cut = pcbnew.SHAPE_POLY_SET()
            for x, y, r in mine:
                cut.AddOutline(_disc(MM(x), MM(y), MM(r + clr)))
            cut.Simplify()
            test.BooleanSubtract(cut)
            # island_necks erodes a fill as KiCad stores it, fractured (holes slit open), and unfractures it first;
            # a boolean's result keeps its holes, and Unfracture on that drops them (KiCad 10): fracture both first
            base.Fracture()
            test.Fracture()
            w = INK.W0
            while w < limit - 1e-9:
                # the island's own items split (island_necks' own test), or its copper eroded at w falls into more
                # pieces than without the vias: gate B's power fan-out has not laid most of the island's own vias
                # yet, so a piece cut off now would cut off the ones it lays there later
                et, gt = INK._groups(test, own, w)
                eb, gb = INK._groups(base, own, w)
                split = len(own) >= 2 and len(gt) != 1 and len(gb) == 1
                if split or (not items_only and et.OutlineCount() > eb.OutlineCount()):
                    out.append((n, mine, w))
                    break
                w = round(w + INK.STEP, 3)
    return out


def in_window(t, x0, y0, x1, y1):
    xs = (TO(t.GetStart().x), TO(t.GetEnd().x))
    ys = (TO(t.GetStart().y), TO(t.GetEnd().y))
    return max(xs) >= x0 and min(xs) <= x1 and max(ys) >= y0 and min(ys) <= y1


def main():
    c = cfg()
    if c is None:
        print("local links: no board.LOCAL_LINKS, nothing to lay")
        return
    b = load_board(PCB)
    PJ.LNAME.update(PJ.layer_names(b))           # before pairs(): side_of reads the layer names
    if gnd_first():
        gnd_vias_first(b)                        # the GND pads' vias first, then the links round them
    nets = nets_to_link(b)
    prs = pairs(b, nets, c["max"])
    keep = PP.keepouts(b)
    ic_refs = [fp.GetReference() for fp in b.GetFootprints() if len(list(fp.Pads())) >= 5]
    # escape strips of other nets' pins (a pin with a gate A fan-out via of its own needs no strip)
    pads = ic_pads(b)
    boxes = escapes.escape_boxes(b)
    owner = strip_owners(boxes, pads)
    fanned = fanned_pins(b, pads)
    boxes = [bx for bx in boxes if owner.get(tuple(bx[:5])) not in fanned]
    L = Layer(b, c, keep, boxes, ic_refs)
    prs, held = power_legs(b, prs, L.bands)       # a power-gate net: its dead-end legs only
    links, failed = {}, []

    def record(k, item, objs, rnd):
        links[k] = dict(net=item[1], item=item, objs=objs, rnd=rnd,
                        geo=[geo(t) for t in objs if t.GetClass() == "PCB_TRACK"],
                        vgeo=[(t.GetPosition().x, t.GetPosition().y, t.GetWidth(pcbnew.F_Cu), t.GetDrill())
                              for t in objs if t.GetClass() == "PCB_VIA"])

    inner = tuple(PP.stack().get("inner_signal", ()))
    import vias
    via = vias.fit(*tuple(BC.get("SIGNAL_VIA", None) or (0.35, 0.2)))
    vias_ok = bool(inner) and c.get("vias", True)

    def unstrip():
        # a pin whose own link is laid needs its escape strip no longer
        gone = fanned | escaped(b, owner)
        L.boxes = [bx for bx in boxes if owner.get(tuple(bx[:5])) not in gone]

    # every pair at the class width first, shortest first; then the ones left at the finer rounds
    for k, item in enumerate(prs):
        got = L.lay(item, 0)
        if got:
            record(k, item, got, 0)
        else:
            failed.append((k, item))
    unstrip()
    for rnd in range(1, len(ROUNDS)):
        left = []
        for k, item in failed:
            got = L.lay(item, rnd)
            if got:
                record(k, item, got, rnd)
            else:
                left.append((k, item))
        failed = left
    # a pair walled in by this tool's own earlier links: take those up, lay the pair, lay them again (or put them all
    # back exactly as they were)
    ripped = 0
    for k, item in list(failed):
        _d, net, a, cc, _side = item[:5]
        if item[5]:
            continue
        x0, x1 = min(a[0], cc[0]) - RIP_WINDOW, max(a[0], cc[0]) + RIP_WINDOW
        y0, y1 = min(a[1], cc[1]) - RIP_WINDOW, max(a[1], cc[1]) + RIP_WINDOW
        near = [j for j, lk in links.items() if lk["net"] != net and any(in_window(t, x0, y0, x1, y1) for t in lk["objs"])]
        if not near or len(near) > RIP_MAX:
            continue
        saved = {j: links.pop(j) for j in near}
        for lk in saved.values():
            for t in lk["objs"]:
                b.Delete(t)
        got, rnd = L.first(item, rounds=range(2, len(ROUNDS)))
        relaid, ok = {}, bool(got)
        if ok:
            later = []
            for j, lk in saved.items():
                g2, r2 = L.first(lk["item"])
                if g2:
                    relaid[j] = (lk["item"], g2, r2)
                else:
                    later.append((j, lk))
            # one a single layer no longer holds goes through signal vias, after the others (its copper island,
            # and so its via phase's targets, may have grown)
            for j, lk in later:
                g2 = L.lay_via(lk["item"], inner, via) if vias_ok and not lk["item"][5] else None
                if not g2:
                    ok = False
                    break
                relaid[j] = (lk["item"], g2, len(ROUNDS))
        if ok:
            record(k, item, got, rnd)
            for j, (it2, g2, r2) in relaid.items():
                record(j, it2, g2, r2)
            failed.remove((k, item))
            ripped += len(saved)
        else:
            for objs in [got or []] + [g2 for _it, g2, _r in relaid.values()]:
                for t in objs:
                    b.Delete(t)
            for j, lk in saved.items():
                lk["objs"] = L.again(lk)
                links[j] = lk
    # a pair no one layer holds: sunk through signal vias over the inner signal layers, before the power copper
    unstrip()
    sunk = 0
    if failed and vias_ok:
        left = []
        for k, item in failed:
            got = L.lay_via(item, inner, via)
            if got:
                record(k, item, got, len(ROUNDS))
                sunk += 1
            else:
                left.append((k, item))
        failed = left
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)
    out = os.environ.get("LOCAL_LINKS_OUT") or os.path.join(os.environ.get("PCB_PROJECT", "."), "gateB")
    os.makedirs(out, exist_ok=True)
    made = [dict(net=lk["net"], a=lk["item"][2][2][:60], c=lk["item"][3][2][:60], round=lk["rnd"],
                 width=round(max((TO(t[4]) for t in lk["geo"]), default=0), 3), tracks=len(lk["objs"]),
                 vias=sum(1 for t in lk["objs"] if t.GetClass() == "PCB_VIA"),
                 layers=sorted({b.GetLayerName(t[5]) for t in lk["geo"]})) for _k, lk in sorted(links.items())]
    left = [dict(net=item[1], a=item[2][2][:60], c=item[3][2][:60], why="no way on its layer") for _k, item in failed]
    held = [dict(net=item[1], a=item[2][2][:60], c=item[3][2][:60]) for item in held]
    json.dump(dict(made=made, left=left, pairs=len(prs), max_mm=c["max"], ripped_and_relaid=ripped, sunk_by_vias=sunk,
                   held_for_power_copper=held), open(os.path.join(out, "local_links.json"), "w"), indent=1)
    print(f"local links: {len(made)} of {len(prs)} short signal pairs laid and locked: {len(made) - sunk} on their "
          f"parts' layer ({ripped} taken up and laid again round a walled-in pair), {sunk} through signal vias"
          + (f"; kept out of {len(L.bands.items)} power link band(s)" if L.bands.items else "")
          + (f"; {len(held)} pair(s) of power-gate nets held for the power copper" if held else "")
          + "".join(f"\n  left {f['net']}: {f['a'][:48]} -> {f['c'][:48]}" for f in left))


if __name__ == "__main__":
    main()
