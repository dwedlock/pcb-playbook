"""IC fan-out at placement (gate A): every signal pin of a fine-pitch IC gets its own via, one short stub from the pad,
before any power copper (the owner 2026-11-01: "Often engineers will do fanout of every IC early to allow for later
routing"; cs_probe's 8-layer route left 110 opens, nearly all at pins of U8, U10, U17, U2 and U39 that had no room
for a via between their neighbours' pads, with the inner layers empty).

Which pins: every pad of a footprint with FANOUT_MIN_PADS or more pads and a pad pitch of FANOUT_MAX_PITCH or less
(QFN, QFP, TSSOP, MSOP), whose net is a signal: not GND, not a Power / HighCurrent / SwitchNode / RF50 / USB90 /
MeterHV net (those have their own gate B or scripted copper), not in board.FANOUT_SKIP_NETS (fnmatch patterns), and
not a net whose other pads are all on two-pad parts anchored to this IC (they route on the top layer).
Where: a dog-bone straight out from the pad end along the pin's long axis; at a pitch under 0.65 mm alternate pins
take an inner and an outer row (0.55 mm further), so every inner via has a channel between two outer ones on the
inner layers. A spot is taken when the via and the stub clear every other-net pad (any layer: a through via), every
via already planned and the board edge; otherwise the other row, further rows and small side shifts are tried.

gen_pcb.py calls reserve() as soon as an IC is placed (its via and stub boxes go into the auto-placer's occupied list,
so no part lands on them) and apply() at the end (the vias and stubs go on the board, locked, in a group named
FANOUT). Gate B keeps them (dangling.py skips the FANOUT group until routing); the router starts from the vias.

    PCB_PROJECT=<board> python run.py fanout_ic <board.kicad_pcb> [--apply]

Standalone: plans every IC on a placed board, writes <board>/gateA/fanout.json (per IC: pins fanned / pins without a
spot) and fanout.png, and with --apply adds the copper to that board.
board.py: FANOUT = {min_pads, max_pitch, row_step, max_rows, clearance, edge}; FANOUT_SKIP_NETS = [patterns];
FANOUT_REFS_SKIP = [refs]; FANOUT_REFS_ADD = [refs] (an IC above max_pitch fanned anyway); FANOUT_NETS_ADD = [(net
pattern, ref pattern)] (fnmatch): pins fanned although the rules above skip their net (cs_probe: OUT_FAULT_N, an
open-drain fault line on three SOT-23 FETs' drains, so a "power-stage" net, and the TS3USB221A mux's USB pins; route 18
left all of them walled in on L1)."""
import collections
import fnmatch
import json
import math
import os
import re
import sys

import pcbnew

import board_cfg as BC
import netnames as NN

MM = pcbnew.FromMM
TO = pcbnew.ToMM
CFG = dict(min_pads=5, max_pitch=0.65, row_step=0.6, hole_gap=0.5, big_pad=1.5, max_rows=5, clearance=0.13, edge=0.5,
           side_shifts=(0.0, 0.25, -0.25, 0.5, -0.5, 0.75, -0.75, 1.0, -1.0),
           # every pin that gets no via of its own leaves on the top layer through a lane past this many via rows
           lanes=True, lane_rows=2,
           # a supply pin of an IC with supply_min_pads or more pads, a pitch of supply_max_pitch or less and no
           # power-stage net, with no decap anchored to it (placement.ANCHOR limit supply_near mm or less), gets its
           # own via into the plane (coarser ICs leave their supply pins to gate B's power fan-out)
           supply_vias=True, supply_min_pads=20, supply_max_pitch=0.45, supply_near=2.0,
           # gate A's escape check judges lanes on ICs this fine (coarser pins turn round a part; routability.py judges)
           escape_max_pitch=0.45,
           # pins finer than this get their vias in alternate rows (a staggered pair); a 0.65 mm row cannot hold
           # side-by-side vias when hole_gap + drill is 0.7 mm (cs_satpower, 0.2 mm Default gaps): set 0.66 there
           stagger_below=0.65)
import density                                   # noqa: E402  the board's density profile (docs/12)
VIA_GAP = density.via_gap()                      # mm, hole to hole between two vias (0.5 legacy, 0.25 house / compact)
if density.name() != "legacy":
    # two vias side by side need pad + clearance between centres and the profile's hole gap; a pitch that holds that
    # takes one row (0.5 mm pitch with the 0.35 mm via and 0.13 mm gap), a finer one still staggers
    import vias as _V
    _vd, _vh = _V.signal_via()
    CFG.update(clearance=density.get("clearance"),
               stagger_below=round(max(_vd + density.get("clearance"), _vh + VIA_GAP) + 0.005, 3))
CFG.update(BC.get("FANOUT", {}) or {})
_DC = BC.get("DEFAULT_CLASS", {}) or {}          # board.py DEFAULT_CLASS: the Default class's track and gap
DEFAULT_W = float(_DC.get("track_width", density.get("track")))
if "clearance" in _DC:
    CFG["clearance"] = max(CFG["clearance"], float(_DC["clearance"]))
SKIP_CLASSES = ("HighCurrent", "Power", "SwitchNode", "RF50", "USB90", "MeterHV")
GROUP = "FANOUT"


def signal_via():
    import vias
    v = BC.get("SIGNAL_VIA", (0.35, 0.2))
    return vias.fit(float(v[0]), float(v[1]))


def _classes():
    try:
        import placement as PL
        return PL.NETCLASSES
    except Exception:
        return {}


def net_rules():
    """{bare net: (class name, track width, clearance)} from placement.NETCLASSES."""
    out = {}
    for cname, c in _classes().items():
        r = c.get("rules", {})
        for n in c.get("nets", []):
            out[NN.bare(n)] = (cname, r.get("track_width", DEFAULT_W), r.get("clearance", CFG["clearance"]))
    return out


def skip_nets():
    s = {"GND"}
    rules = net_rules()
    s |= {n for n, (c, _, _) in rules.items() if c in SKIP_CLASSES}
    s |= {NN.bare(n) for n in BC.get("POWER_NETS_EXTRA", ())}
    s |= {NN.bare(n) for n in BC.get("SCRIPTED_XTAL", ())}            # crystals: scripted short links at gate B
    s |= {NN.bare(n) for n in BC.get("ISLAND_NETS", ())}             # gate B power: islands, via arrays, upgrades
    s |= {NN.bare(v[0]) for v in (BC.get("POWER_LINK_ARRAYS", {}) or {}).values()}
    s |= {NN.bare(v[0]) for v in BC.get("POWER_VIA_UPGRADE", ())}
    try:
        import power_paths
        for pth in getattr(power_paths, "PATHS", []):
            s.add(NN.bare(pth[0] if isinstance(pth, (tuple, list)) else pth.get("net", "")))
    except Exception:
        pass
    return s


def supply_nets():
    """The supply rails a fine-pitch IC's supply pin may take a fan-out via on: Power class nets, island nets and
    POWER_NETS_EXTRA (not GND, not a HighCurrent / SwitchNode / RF50 / USB90 / MeterHV net)."""
    rules = net_rules()
    s = {n for n, (c, _, _) in rules.items() if c == "Power"}
    s |= {NN.bare(n) for n in BC.get("ISLAND_NETS", ())} | {NN.bare(n) for n in BC.get("POWER_NETS_EXTRA", ())}
    bad = {n for n, (c, _, _) in rules.items() if c in SKIP_CLASSES and c != "Power"}
    return s - bad - {"GND"} - set(BC.get("GROUND_NETS", ()))


def _pin_anchors():
    """{(IC ref, pin): [(part ref, pin-anchor limit mm)]} from placement.ANCHOR."""
    try:
        import placement as PL
        from design import ROLE
    except Exception:
        return {}
    lim0 = getattr(PL, "PIN_LIMIT", 1.5)
    out = {}
    for r, a in PL.ANCHOR.items():
        if isinstance(a[0], str) and len(a) > 1:
            out.setdefault((ROLE.get(a[0], a[0]), str(a[1])), []).append((ROLE.get(r, r), a[2] if len(a) > 2 else lim0))
    return out


def _anchors():
    try:
        import placement as PL
        from design import ROLE
        return {ROLE.get(r, r): (ROLE.get(a[0], a[0]) if isinstance(a[0], str) else None)
                for r, a in PL.ANCHOR.items()}
    except Exception:
        return {}


def pitch(fp):
    pts = [p.GetPosition() for p in fp.Pads() if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)]
    best = 1e9
    for i, a in enumerate(pts):
        for c in pts[i + 1:]:
            d = math.hypot(a.x - c.x, a.y - c.y)
            if d > 0:
                best = min(best, d)
    return TO(best) if best < 1e9 else 1e9


def fan_parts(b):
    """The footprints to fan out."""
    add = set(BC.get("FANOUT_REFS_ADD", ()))
    skip = set(BC.get("FANOUT_REFS_SKIP", ()))
    out = []
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        if ref in skip:
            continue
        n = sum(1 for p in fp.Pads() if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN))
        if ref in add or (n >= CFG["min_pads"] and pitch(fp) <= CFG["max_pitch"] + 1e-6):
            out.append(fp)
    return out



def row_step(pt, vdrill):
    """The distance between two staggered via rows (mm) at pin pitch `pt`: CFG row_step, or more when the board's via
    hole needs it. Neighbouring pins sit in different rows, one pitch apart sideways, and their holes must be hole_gap
    apart: a 0.3 mm hole at 0.5 mm pitch needs 0.65 mm where a 0.2 mm hole fits in 0.6 (rounded up to 0.05 mm)."""
    need = vdrill + min(CFG["hole_gap"], VIA_GAP)
    if need <= pt:
        return CFG["row_step"]
    return max(CFG["row_step"], math.ceil(math.sqrt(need * need - pt * pt) * 20 - 1e-6) / 20)

class Planner:
    """Plans fan-out vias against the pads of the footprints in `placed` (refs; None = every footprint on the board)."""

    def __init__(self, b, edge=None):
        self.b = b
        self.vd, self.vdrill = signal_via()
        # JLC's via hole to track / inner copper is 0.2 mm (vias.HOLE_CLEARANCE): at a 0.35 / 0.2 mm via a 0.13 mm
        # copper clearance already keeps it (0.205 mm), at an approved 0.3 / 0.2 mm via it does not (0.18 mm; cs_hive's
        # floorplan DRC 2026-11-18: 34 hole_clearance errors), so a via keeps the larger of the two from other copper
        import vias as _V
        self.hole_extra = max(0.0, _V.HOLE_CLEARANCE - (self.vd - self.vdrill) / 2)
        self.rules = net_rules()
        self.skip = skip_nets()
        self.pats = list(BC.get("FANOUT_SKIP_NETS", ()))
        self.force = [(str(q), str(r)) for q, r in BC.get("FANOUT_NETS_ADD", ())]
        self.anchor = _anchors()
        self.pin_anchor = _pin_anchors()
        self.supply = supply_nets()
        self.vias = []           # (x, y, net) KiCad mm
        # (x0, y0, x1, y1[, net]) KiCad mm: no via on another net here (a pin's top-layer lead out, a decap's spot)
        self.lanes = []
        self.laned = set()       # the ICs whose lanes are in
        self.lane_of = {}        # (IC ref, pin) -> its lane
        self.stubs = []          # (x0, y0, x1, y1, w, net)
        self.plan = []
        bb = b.GetBoardEdgesBoundingBox()
        self.edge = edge or (TO(bb.GetX()), TO(bb.GetY()), TO(bb.GetRight()), TO(bb.GetBottom()))
        self.keep = [z for z in b.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
        for fp in b.GetFootprints():          # module antenna keep-outs live in the footprint
            self.keep += [z for z in fp.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowVias()]
        net_pads, self.big_nets, self.holes = {}, set(), []
        for fp in b.GetFootprints():
            for p in fp.Pads():
                n = NN.bare(p.GetNetname())
                if n:
                    net_pads.setdefault(n, []).append((fp.GetReference(), len(list(fp.Pads()))))
                    # power-stage nets: on a FET, inductor or fuse, or on a pad CFG big_pad (1.5 mm) or more across
                    if len(list(fp.Pads())) <= 8 and (re.match(r"(Q|L|F)\d", fp.GetReference()) or (
                            p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
                            and min(TO(p.GetSize().x), TO(p.GetSize().y)) >= CFG["big_pad"])):
                        self.big_nets.add(n)
        self.net_pads = net_pads
        # power-stage ICs (a pad on a HighCurrent or SwitchNode net: converters, eFuses): no supply fan-out vias
        stage = {n for n, (c, _, _) in self.rules.items() if c in ("HighCurrent", "SwitchNode")} - {"GND"} - \
            {NN.bare(g) for g in BC.get("GROUND_NETS", ())}
        self.power_ics = {fp.GetReference() for fp in b.GetFootprints()
                          if any(NN.bare(p.GetNetname()) in stage for p in fp.Pads())}

    def clr(self, a, c):
        return max(self.rules.get(a, ("", 0, CFG["clearance"]))[2], self.rules.get(c, ("", 0, CFG["clearance"]))[2],
                   CFG["clearance"])

    def vclr(self, a, c):
        """A via's pad edge to another net's copper: the class clearance, or more where the hole clearance needs it."""
        return max(self.clr(a, c), self.hole_extra)

    def width(self, net, pad_w):
        w = self.rules.get(net, ("", DEFAULT_W, 0))[1] if net in self.rules else DEFAULT_W
        return max(STUB_MIN, min(w, pad_w))

    def wants(self, fp, p):
        raw = p.GetNetname()
        if not raw or raw.startswith("unconnected-") or p.GetAttribute() not in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN):
            return None
        n = NN.bare(raw)
        ref = fp.GetReference()
        others = [(r, k) for r, k in self.net_pads.get(n, []) if r != ref]
        if any(fnmatch.fnmatch(n, q) and fnmatch.fnmatch(ref, r) for q, r in self.force):
            return n if others else None  # board.FANOUT_NETS_ADD: fanned whatever the rules below say
        if any(fnmatch.fnmatch(n, q) for q in self.pats):
            return None
        if n in self.skip:
            return n if self.supply_via(fp, p, n) else None
        if n in self.big_nets:
            return None                   # a net on a power-size pad (an FET, an inductor, a 0805+ part): gate B's
        if not others:
            return None
        if all(k <= 2 and self.anchor.get(r) == ref for r, k in others):
            return None                   # only this IC's own anchored passives: a top-layer link
        return n

    def supply_via(self, fp, p, n):
        """A fine-pitch IC's supply pin with no decap anchored beside it gets a via of its own into the plane, straight
        out like a signal's (the owner 2026-11-04: "please dont route underbody where possible": cs_probe's RP2350 pins 64
        and 68 had been tied to vias under the body)."""
        if not CFG["supply_vias"] or n not in self.supply or fp.GetReference() in self.power_ics:
            return False
        if sum(1 for q in fp.Pads() if q.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)) < \
                CFG["supply_min_pads"] or pitch(fp) > CFG["supply_max_pitch"] + 1e-6:
            return False
        return not any(lim <= CFG["supply_near"] for _r, lim in self.pin_anchor.get((fp.GetReference(), p.GetNumber()), ()))

    def lead_width(self, ic, p, n):
        """A top-layer lead (or a supply via's stub) between the neighbours' vias one pitch away: as wide as the pad less
        0.02 and no wider than leaves the class clearance to those vias (0.4 mm pitch, Power 0.15 mm: 0.14 mm)."""
        Wd = min(TO(p.GetSize().x), TO(p.GetSize().y))
        cl = max(self.clr(n, ""), CFG["clearance"])
        return max(0.1, min(Wd - 0.02, 2 * (pitch(ic) - self.vd / 2 - cl) - 0.01)), cl

    def _pads_near(self, x, y, r, placed):
        c = pcbnew.VECTOR2I(MM(x), MM(y))
        R = MM(r)
        for fp in self.b.GetFootprints():
            if placed is not None and fp.GetReference() not in placed:
                continue
            bb = fp.GetBoundingBox(False)
            if not (bb.GetLeft() - R < c.x < bb.GetRight() + R and bb.GetTop() - R < c.y < bb.GetBottom() + R):
                continue
            for p in fp.Pads():
                yield fp, p

    def clear(self, net, own, path, w, placed):
        """Is a via at the end of `path` (pad centre, [45-degree knee,] via; KiCad mm) and its stub clear of everything
        of another net?"""
        vx, vy = path[-1]
        vr = self.vd / 2
        vr_lane = vr + max(0.0, self.hole_extra - CFG["clearance"])   # a lane box carries CFG clearance already
        x0, y0, x1, y1 = self.edge
        if not (x0 + CFG["edge"] + vr <= vx <= x1 - CFG["edge"] - vr and y0 + CFG["edge"] + vr <= vy <= y1 - CFG["edge"] - vr):
            return False
        v = pcbnew.VECTOR2I(MM(vx), MM(vy))
        for z in self.keep:
            if z.Outline().Contains(v):
                return False
        for ln in self.lanes:
            lx0, ly0, lx1, ly1 = ln[:4]
            if len(ln) > 4 and ln[4] == net:
                continue
            if lx0 - vr_lane < vx < lx1 + vr_lane and ly0 - vr_lane < vy < ly1 + vr_lane:
                return False
            for (ax, ay), (bx, by) in zip(path, path[1:]):
                for k in range(11):
                    qx, qy = ax + (bx - ax) * k / 10, ay + (by - ay) * k / 10
                    if lx0 - w / 2 < qx < lx1 + w / 2 and ly0 - w / 2 < qy < ly1 + w / 2:
                        return False
        circ = pcbnew.SHAPE_CIRCLE(v, MM(vr))
        segs = [pcbnew.SEG(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])), pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
                for a, c in zip(path, path[1:])]
        for fp, p in self._pads_near(vx, vy, 2.0, placed):
            pn = NN.bare(p.GetNetname())
            if p is own:
                # the via must not sit on its own pad (no via-in-pad); the stub starts inside it
                if p.GetEffectiveShape(pcbnew.F_Cu).Collide(circ, 0):
                    return False
                continue
            lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
            sh = p.GetEffectiveShape(lay)
            if pn == net and pn:
                # a pad of the same net may be close, but the via never lands in it (no via-in-pad, IPC check 1:
                # cs_probe gate A put U2.11's TS via inside R7.1)
                if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN) and sh.Collide(circ, 0):
                    return False
                continue
            c = MM(self.clr(net, pn))
            if sh.Collide(circ, MM(self.vclr(net, pn))):
                return False
            if p.IsOnLayer(pcbnew.F_Cu if own.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu) and \
                    any(sh.Collide(sg, c + MM(w / 2)) for sg in segs):
                return False
        hole = self.vdrill + min(CFG["hole_gap"], VIA_GAP)         # via to via: the profile's gap (0.5 mm legacy)
        for (ox, oy, on) in self.vias:
            d = math.hypot(ox - vx, oy - vy)
            if d < hole - 1e-6 or (on != net and d < self.vd + self.clr(net, on) - 1e-6):
                return False
        for fp, p in self._pads_near(vx, vy, 3.0, placed):
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                q = p.GetPosition()
                dr = TO(max(p.GetDrillSize().x, p.GetDrillSize().y))
                if math.hypot(TO(q.x) - vx, TO(q.y) - vy) < (self.vdrill + dr) / 2 + CFG["hole_gap"] - 1e-6:
                    return False
        for (sx0, sy0, sx1, sy1, sw, sn) in self.stubs:
            if sn == net:
                continue
            s2 = pcbnew.SEG(pcbnew.VECTOR2I(MM(sx0), MM(sy0)), pcbnew.VECTOR2I(MM(sx1), MM(sy1)))
            c = MM(self.clr(net, sn))
            if s2.Distance(v) < MM(vr + sw / 2 + self.vclr(net, sn)) or any(s2.Distance(sg) < MM(w / 2 + sw / 2) + c for sg in segs):
                return False
        for (ox, oy, on) in self.vias:
            if on != net and any(sg.Distance(pcbnew.VECTOR2I(MM(ox), MM(oy))) < MM(vr + w / 2) + MM(self.vclr(net, on))
                                 for sg in segs):
                return False
        return True

    def fan(self, fp, placed=None):
        """Plan fp's fan-out; returns its rows [{ref, pin, net, pad, via, width, ok}]."""
        if CFG["lanes"] and fp.GetReference() not in self.laned:
            self.exit_lanes(fp)
        c = fp.GetPosition()
        cx, cy = TO(c.x), TO(c.y)
        pts = []
        for p in fp.Pads():
            n = self.wants(fp, p)
            if not n:
                continue
            q = p.GetPosition()
            px, py = TO(q.x), TO(q.y)
            sz = p.GetSize()
            a = math.radians(p.GetOrientationDegrees())
            L, Wd = TO(sz.x), TO(sz.y)
            if L < Wd:
                L, Wd = Wd, L
                a += math.pi / 2
            dx, dy = math.cos(a), -math.sin(a)          # KiCad y down: angle counter-clockwise on screen
            if (px - cx) * dx + (py - cy) * dy < 0:
                dx, dy = -dx, -dy
            if abs(L - Wd) < 1e-3:                     # square pad: straight away from the part centre, on one axis
                if abs(px - cx) >= abs(py - cy):
                    dx, dy = (1.0 if px > cx else -1.0), 0.0
                else:
                    dx, dy = 0.0, (1.0 if py > cy else -1.0)
            pts.append((p, n, px, py, dx, dy, L, Wd))
        # row parity: rank along each side (pins pointing the same way, ordered across the pin axis)
        sides = {}
        for t in pts:
            key = (round(t[4], 2), round(t[5], 2))
            sides.setdefault(key, []).append(t)
        pt = pitch(fp)
        stagger = pt < CFG["stagger_below"]
        step = self.row_step(pt) if stagger else CFG["row_step"]
        rows = []
        for key, lst in sides.items():
            dx, dy = key
            lst.sort(key=lambda t: t[2] * -dy + t[3] * dx)
            lat0 = min(t[2] * -dy + t[3] * dx for t in lst)
            for k, (p, n, px, py, dx, dy, L, Wd) in enumerate(lst):
                w = self.width(n, Wd)
                if n in self.supply:
                    w = max(STUB_MIN, min(w, self.lead_width(fp, p, n)[0]))
                base = L / 2 + self.vd / 2 + 0.1
                pref = int(round(((px * -dy + py * dx) - lat0) / pt)) % 2 if stagger else 0
                order = [pref, 1 - pref] + list(range(2, CFG["max_rows"])) if stagger else list(range(CFG["max_rows"]))
                got = None
                for row in order:
                    d = base + row * step
                    for sh in CFG["side_shifts"]:
                        vx = px + dx * d - dy * sh
                        vy = py + dy * d + dx * sh
                        if sh:                       # a side shift jogs at 45 degrees (H / V / 45 copper only)
                            kx, ky = px + dx * (d - abs(sh)), py + dy * (d - abs(sh))
                            path = [(px, py), (kx, ky), (vx, vy)]
                        else:
                            path = [(px, py), (vx, vy)]
                        if self.clear(n, p, path, w, placed):
                            got = path
                            break
                    if got:
                        break
                r = dict(ref=fp.GetReference(), pin=p.GetNumber(), net=n, pad=[round(px, 3), round(py, 3)],
                         via=[round(got[-1][0], 3), round(got[-1][1], 3)] if got else None,
                         path=[[round(x, 4), round(y, 4)] for x, y in got] if got else None, width=w, ok=bool(got))
                if got:
                    self.vias.append((got[-1][0], got[-1][1], n))
                    for a, c in zip(got, got[1:]):
                        self.stubs.append((a[0], a[1], c[0], c[1], w, n))
                rows.append(r)
        self.plan += rows
        return rows

    def row_step(self, pt):
        return row_step(pt, self.vdrill)

    def lane(self, ic, pin, cap):
        """The spot (KiCad mm box) in front of `ic`'s pad `pin` that its decap `cap` (a footprint) takes: as wide as the
        cap's courtyard is narrow and as deep as it is long, plus the placer's margins and the via clearance, from the
        pad's outer end."""
        pad = next((p for p in ic.Pads() if p.GetNumber() == pin), None)
        if pad is None:
            return None
        c = ic.GetPosition()
        q = pad.GetPosition()
        px, py, cx, cy = TO(q.x), TO(q.y), TO(c.x), TO(c.y)
        sz = pad.GetSize()
        a = math.radians(pad.GetOrientationDegrees())
        L, Wd = TO(sz.x), TO(sz.y)
        if L < Wd:
            L, Wd = Wd, L
            a += math.pi / 2
        dx, dy = round(math.cos(a)), round(-math.sin(a))
        if (px - cx) * dx + (py - cy) * dy < 0:
            dx, dy = -dx, -dy
        if dx == 0 and dy == 0:
            return None
        cb = cap.GetCourtyard(pcbnew.B_CrtYd if cap.IsFlipped() else pcbnew.F_CrtYd).BBox()
        if cb.GetWidth() == 0:
            cb = cap.GetBoundingBox(False)
        # + the auto-placer's margins round the cap (0.1 + 0.1) and the via / stub boxes' clearance on each side
        grow = 2 * (0.2 + CFG["clearance"]) + 0.1
        long_ = max(TO(cb.GetWidth()), TO(cb.GetHeight())) + grow + 0.6       # it sits outside the IC's courtyard
        short = min(TO(cb.GetWidth()), TO(cb.GetHeight())) + grow
        e = L / 2 + 0.05
        if dx:
            x0, x1 = sorted((px + dx * e, px + dx * (e + long_)))
            return (x0, py - short / 2, x1, py + short / 2)
        y0, y1 = sorted((py + dy * e, py + dy * (e + long_)))
        return (px - short / 2, y0, px + short / 2, y1)

    def pad_clash(self, fp, vias=None, stubs=None):
        """[(kind, net, x, y)]: the planned vias and stubs (default: all planned so far) that a pad of fp comes closer to
        than the class clearance, and same-net vias inside one of its pads (no via-in-pad)."""
        vias = self.vias if vias is None else vias
        stubs = self.stubs if stubs is None else stubs
        vr = self.vd / 2
        out = []
        for p in fp.Pads():
            if p.GetAttribute() not in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN):
                continue
            pn = NN.bare(p.GetNetname())
            lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
            sh = p.GetEffectiveShape(lay)
            bb = p.GetBoundingBox()
            bx0, by0, bx1, by1 = TO(bb.GetLeft()) - 1, TO(bb.GetTop()) - 1, TO(bb.GetRight()) + 1, TO(bb.GetBottom()) + 1
            for (vx, vy, vn) in vias:
                if not (bx0 < vx < bx1 and by0 < vy < by1):
                    continue
                circ = pcbnew.SHAPE_CIRCLE(pcbnew.VECTOR2I(MM(vx), MM(vy)), MM(vr))
                if vn == pn and pn:
                    if sh.Collide(circ, 0):
                        out.append(("via", vn, vx, vy))
                    continue
                if sh.Collide(circ, MM(self.clr(pn, vn))):
                    out.append(("via", vn, vx, vy))
            for (sx0, sy0, sx1, sy1, sw, sn) in stubs:
                if (sn == pn and pn) or max(sx0, sx1) < bx0 or min(sx0, sx1) > bx1 or max(sy0, sy1) < by0 or min(sy0, sy1) > by1:
                    continue
                sg = pcbnew.SEG(pcbnew.VECTOR2I(MM(sx0), MM(sy0)), pcbnew.VECTOR2I(MM(sx1), MM(sy1)))
                if sh.Collide(sg, MM(self.clr(pn, sn) + sw / 2)):
                    out.append(("stub", sn, sx1, sy1))
        return out

    def exit_lanes(self, ic):
        """Thin lanes (KiCad mm boxes, with their net) straight out of every connected pin of ic that gets no fan-out via
        of its own and so leaves on the top layer (a supply pin to its decap, a USB or RF pin, a pin to its anchored
        resistor; a GND pin too when ic has no exposed GND pad): the lead as wide as lead_width, plus the class
        clearance each side, from the pad end past CFG lane_rows via rows, so no neighbour's via (a side-shifted one)
        takes the lead's path. Returns the lanes added to self.lanes."""
        self.laned.add(ic.GetReference())
        c = ic.GetPosition()
        cx, cy = TO(c.x), TO(c.y)
        ep = any(NN.bare(q.GetNetname()) == "GND" and min(TO(q.GetSize().x), TO(q.GetSize().y)) >= 1.0 for q in ic.Pads())
        added = []
        for p in ic.Pads():
            raw = p.GetNetname()
            n = NN.bare(raw)
            if not raw or raw.startswith("unconnected-") or (n == "GND" and ep) or \
                    p.GetAttribute() not in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN) or self.wants(ic, p):
                continue
            q = p.GetPosition()
            px, py = TO(q.x), TO(q.y)
            L, Wd = TO(p.GetSize().x), TO(p.GetSize().y)
            a = math.radians(p.GetOrientationDegrees())
            if L < Wd:
                L, Wd = Wd, L
                a += math.pi / 2
            if abs(L - Wd) < 1e-3:
                continue                               # a square pad (an exposed pad): no pin axis
            dx, dy = round(math.cos(a)), round(-math.sin(a))
            if (px - cx) * dx + (py - cy) * dy < 0:
                dx, dy = -dx, -dy
            lead, cl = self.lead_width(ic, p, n)
            half = lead / 2 + cl
            e0 = L / 2
            e1 = L / 2 + self.vd + 0.1 + (CFG["lane_rows"] - 1) * CFG["row_step"] + cl
            if dx:
                x0, x1 = sorted((px + dx * e0, px + dx * e1))
                ln = (x0, py - half, x1, py + half, n, (dx, "x"))
            else:
                y0, y1 = sorted((py + dy * e0, py + dy * e1))
                ln = (px - half, y0, px + half, y1, n, (dy, "y"))
            self.lanes.append(ln)
            self.lane_of[(ic.GetReference(), p.GetNumber())] = ln
            added.append(ln)
        return added

    def boxes(self, rows):
        """KiCad-mm boxes (x0, y0, x1, y1, kind) a placed part must keep clear of: each via (both sides) and stub."""
        out = []
        for r in rows:
            if not r["ok"]:
                continue
            vx, vy = r["via"]
            m = self.vd / 2 + CFG["clearance"]
            out.append((vx - m, vy - m, vx + m, vy + m, "both"))
            h = r["width"] / 2 + CFG["clearance"]
            for (ax, ay), (bx, by) in zip(r["path"], r["path"][1:]):
                out.append((min(ax, bx) - h, min(ay, by) - h, max(ax, bx) + h, max(ay, by) + h, "stub"))
        return out


# ---------------------------------------------------------------- nudge: room for the fan-out on the top side
# The owner 2026-11-04 (cs_probe route 4 left 36 signal opens, 19 at RP2350 pins with no fan-out spot: its pinned decaps sat
# about 1 mm out, on the second via row): "please dont route underbody where possible. All ICs can be routed ontop, it
# might just need some of the supporting components nudged outward". So before an IC's fan-out is planned round parts
# already placed beside it, its fan-out is planned once WITHOUT them (the ideal spots: two staggered rows straight out),
# and every small part whose pads would clash with one of those vias or stubs moves straight out from the IC, by the
# least distance that clears them (0.05 mm steps up to NUDGE max), pushing the small parts behind it out the same way.
# The real fan-out is then planned round the parts in their new spots. Pins that leave on the top layer to one of those
# parts (a supply pin to its decap) keep a thin lane through the via rows (Planner.exit_lanes).
NUDGE = dict(max=1.5, step=0.05, slide=0.6, reach=3.5, depth=3, pads=3, tries=400, shove=1.0)
NUDGE.update(BC.get("FANOUT_NUDGE_CFG", {}) or {})


def _ring_box(ic):
    pts = [p.GetPosition() for p in ic.Pads() if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)]
    xs, ys = [TO(q.x) for q in pts], [TO(q.y) for q in pts]
    return min(xs), min(ys), max(xs), max(ys)


def ring_parts(ic, fps, movable=None, reach=None):
    """The small parts (NUDGE pads or fewer, refs in `movable` when given) with a pad within reach mm of ic's pad ring."""
    reach = NUDGE["reach"] if reach is None else reach
    x0, y0, x1, y1 = _ring_box(ic)
    out = []
    for fp in fps:
        r = fp.GetReference()
        if fp is ic or r == ic.GetReference() or (movable is not None and r not in movable):
            continue
        pads = [p for p in fp.Pads() if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)]
        if not pads or len(list(fp.Pads())) > NUDGE["pads"]:
            continue
        if any(x0 - reach < TO(p.GetPosition().x) < x1 + reach and y0 - reach < TO(p.GetPosition().y) < y1 + reach
               for p in pads):
            out.append(fp)
    return out


def _axes(ic, fp):
    """Outward unit axes (KiCad, y down) from ic to fp, best first: the side fp sits beyond; off a corner, both sides
    and the diagonal."""
    x0, y0, x1, y1 = _ring_box(ic)
    q = fp.GetPosition()
    fx, fy = TO(q.x), TO(q.y)
    ox = fx - x1 if fx > x1 else x0 - fx if fx < x0 else -1.0
    oy = fy - y1 if fy > y1 else y0 - fy if fy < y0 else -1.0
    sx = 1.0 if fx > (x0 + x1) / 2 else -1.0
    sy = 1.0 if fy > (y0 + y1) / 2 else -1.0
    if ox > 0 and oy > 0:
        k = math.sqrt(0.5)
        return [(sx, 0.0), (0.0, sy), (sx * k, sy * k)] if ox >= oy else [(0.0, sy), (sx, 0.0), (sx * k, sy * k)]
    if ox > 0:
        return [(sx, 0.0)]
    if oy > 0:
        return [(0.0, sy)]
    return []                                  # under the body: not a ring part's place


def nudge(P, ic, ring, placed, fits, move, log=None, pushable=None, ok=None):
    """Move the parts in `ring` (footprints) out of ic's ideal fan-out spots. P: the Planner (other ICs' vias already
    planned); placed: the refs P.fan sees as placed (None: every footprint); fits(fp) -> the blockers (refs, or other
    tags) of fp's courtyard at its present spot, [] when free; move(fp, dx, dy, rot) moves fp by KiCad mm and turns it rot
    degrees about its own position, keeping the caller's books; pushable: the footprints a moved part may push out of
    its way (default: ring); ok(fp): a further test of a part's new spot (its pin-anchor limit). Each clashing part
    takes the cheapest spot that clears every planned via and stub: straight out first (0.05 mm steps up to NUDGE max),
    then with a slide along the IC's side (up to NUDGE slide), then turned 90 degrees. Returns {ref: (dx, dy, rot)} of the
    parts moved; a part that found no spot gets a line in log."""
    log = [] if log is None else log
    ring_refs = {f.GetReference() for f in ring}
    by_ref = {f.GetReference(): f for f in (pushable or [])}
    by_ref.update({f.GetReference(): f for f in ring})
    nv, ns, npl = len(P.vias), len(P.stubs), len(P.plan)
    if placed is None:
        placed = {f.GetReference() for f in P.b.GetFootprints()}
    P.fan(ic, placed=set(placed) - ring_refs)
    vias, stubs = list(P.vias), list(P.stubs)          # every planned via / stub, this IC's ideal ones included
    lanes = [(ln, pcbnew.SHAPE_RECT(pcbnew.VECTOR2I(MM(ln[0]), MM(ln[1])), MM(ln[2] - ln[0]), MM(ln[3] - ln[1])))
             for ln in escape_lanes(P, ic)]

    def lane_hit(fp):
        """The lanes of ic (other nets) that a pad of fp sits on."""
        out = []
        for p in fp.Pads():
            pn = NN.bare(p.GetNetname())
            lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
            for ln, box in lanes:
                if ln[4] == pn and pn:
                    continue
                if p.GetEffectiveShape(lay).Collide(box, 0):
                    out.append(("lane", ln[4], (ln[0] + ln[2]) / 2, (ln[1] + ln[3]) / 2))
        return out

    def clash(fp):
        return P.pad_clash(fp, vias, stubs) or lane_hit(fp)
    del P.vias[nv:]
    del P.stubs[ns:]
    del P.plan[npl:]
    journal = []
    base = {r: set(fits(f)) for r, f in by_ref.items()}    # overlaps a part already had: not the nudge's to judge
    step = NUDGE["step"]

    def mv(fp, dx, dy, rot=0):
        move(fp, dx, dy, rot)
        journal.append((fp, dx, dy, rot))

    def rollback(n):
        while len(journal) > n:
            fp, dx, dy, rot = journal.pop()
            move(fp, -dx, -dy, -rot)

    def push(fp, vec, depth, chain, rot=0):
        """Move fp by vec (and rot); shove each part it then meets along vec's direction by the least that frees it.
        True when fp and every part shoved sit clear; else everything is put back."""
        n0 = len(journal)
        ref = fp.GetReference()
        top = not chain                    # the part being nudged (not one it shoves): its reasons go in `why`
        dbg = top and os.environ.get("FANOUT_NUDGE_DEBUG") == ref
        mv(fp, vec[0], vec[1], rot)
        h = clash(fp)
        if h or (ok is not None and not ok(fp)):
            if top:
                why[f"meets the {h[0][0]} of {h[0][1]}" if h else "over its pin-anchor limit"] += 1
            if dbg:
                print(f"    nudge {ref} {vec[0]:+.2f},{vec[1]:+.2f} r{rot}: {h[:2] if h else 'pin-anchor limit'}")
            rollback(n0)
            return False
        L = math.hypot(*vec)
        u = (vec[0] / L, vec[1] / L) if L > 1e-9 else None
        for _ in range(6):
            bad = [r for r in fits(fp) if r != ref and r not in base.get(ref, ())]
            if not bad:
                return True
            q = by_ref.get(bad[0])
            if q is None or u is None or bad[0] in chain or depth <= 0:
                if top:
                    why[f"blocked by {bad[0]}" + ("" if q is not None else " (fixed)")] += 1
                    blk.add(bad[0])
                if dbg:
                    print(f"    nudge {ref} {vec[0]:+.2f},{vec[1]:+.2f} r{rot}: blocked by {bad}")
                rollback(n0)
                return False
            mark, freed = len(journal), False
            # the blocker goes the mover's way first; then away from the mover along x and along y (cs_probe C34: a
            # decap turned into the column beside the RP2350's QSPI pins needs its neighbours C30 and C36 to make room
            # along the side, not further out, where the flash sits)
            qc, fc = q.GetPosition(), fp.GetPosition()
            ddx, ddy = TO(qc.x - fc.x), TO(qc.y - fc.y)
            dirs = [(u, int((L + 0.5) / step))]
            for d in (((1.0 if ddx >= 0 else -1.0), 0.0), (0.0, (1.0 if ddy >= 0 else -1.0))):
                if abs(d[0] * u[0] + d[1] * u[1]) < 0.999:
                    dirs.append((d, int(NUDGE["shove"] / step)))
            for dvec, kmax in dirs:
                for k in range(1, kmax + 1):
                    if push(q, (dvec[0] * k * step, dvec[1] * k * step), depth - 1, chain | {ref}):
                        if bad[0] not in fits(fp):
                            freed = True
                            break
                        rollback(mark)
                if freed:
                    break
            if not freed:
                if top:
                    why[f"blocked by {bad[0]}, which could not be shoved"] += 1
                    blk.add(bad[0])
                if dbg:
                    print(f"    nudge {ref} {vec[0]:+.2f},{vec[1]:+.2f} r{rot}: {bad[0]} would not shove")
                rollback(n0)
                return False
        rollback(n0)
        return False

    def candidates(fp):
        out = []
        slides = [0.0] + [s * k * step for k in range(1, int(NUDGE["slide"] / step + 1e-9) + 1) for s in (1, -1)]
        for ai, ax in enumerate(_axes(ic, fp)):
            lat = (-ax[1], ax[0])
            for k in range(0, int(NUDGE["max"] / step + 1e-9) + 1):
                d = k * step
                for s in slides:
                    for rot in ((0, 90) if len(list(fp.Pads())) == 2 else (0,)):
                        if d == 0 and s == 0 and rot == 0:
                            continue
                        cost = d + 1.5 * abs(s) + (0.3 if rot else 0.0) + 0.2 * ai
                        if cost <= NUDGE["max"] + 0.3:
                            out.append((cost, (ax[0] * d + lat[0] * s, ax[1] * d + lat[1] * s), rot))
        return [c for c in sorted(out, key=lambda c: c[0])][:NUDGE["tries"]]

    c = ic.GetPosition()
    order = sorted(ring, key=lambda f: math.hypot(TO(f.GetPosition().x - c.x), TO(f.GetPosition().y - c.y)))
    orig = {r: (TO(f.GetPosition().x), TO(f.GetPosition().y), f.GetOrientationDegrees()) for r, f in by_ref.items()}

    def settle(fp):
        return any(push(fp, vec, NUDGE["depth"], set(), rot) for _cost, vec, rot in candidates(fp))

    def reset(fp):
        """fp back where it was before this nudge (journalled, so a rollback moves it out again)."""
        x0, y0, o0 = orig[fp.GetReference()]
        dx, dy = x0 - TO(fp.GetPosition().x), y0 - TO(fp.GetPosition().y)
        dr = round(o0 - fp.GetOrientationDegrees()) % 360
        if abs(dx) > 1e-6 or abs(dy) > 1e-6 or dr:
            mv(fp, dx, dy, dr)

    left = []
    for fp in order:
        hit = clash(fp)
        if not hit:
            continue
        why, blk = collections.Counter(), set()
        if not settle(fp):
            left.append((fp, hit, why, blk))
    # second chance (cs_probe C34, the RP2350's QSPI decap: C30, moved first, took the only room it had): the ring
    # parts that blocked a part go back, the part takes its spot first, and they settle again after it
    for fp, hit, why0, blk0 in left:
        mark = len(journal)
        movers = [by_ref[r] for r in sorted(blk0) if r in ring_refs and r in by_ref]
        for f in movers:
            reset(f)
        why, blk = collections.Counter(), set()
        if movers and settle(fp) and all(not clash(f) or settle(f) for f in movers):
            continue
        rollback(mark)
        log.append(f"{fp.GetReference()} found no spot clear of {ic.GetReference()}'s fan-out within "
                   f"{NUDGE['max']} mm (its pads meet the {hit[0][0]} of {hit[0][1]}); the spots tried: "
                   + ", ".join(f"{k} {n}" for k, n in why0.most_common(4)))
    moved = {}
    for fp, dx, dy, rot in journal:
        m = moved.get(fp.GetReference(), (0.0, 0.0, 0))
        moved[fp.GetReference()] = (m[0] + dx, m[1] + dy, (m[2] + rot) % 360)
    return {r: (round(dx, 3), round(dy, 3), rot) for r, (dx, dy, rot) in moved.items() if abs(dx) + abs(dy) > 1e-6 or rot}


def _trim(ln, cl):
    x0, y0, x1, y1 = ln[:4]
    end = ln[5] if len(ln) > 5 else None          # (+1 / -1, axis) of the outward end, when known
    if end is None:
        return ln[:4]
    s, ax = end
    if ax == "x":
        return (x0, y0, x1 - cl, y1) if s > 0 else (x0 + cl, y0, x1, y1)
    return (x0, y0, x1, y1 - cl) if s > 0 else (x0, y0 + cl, x1, y1)


# ---------------------------------------------------------------- escape check (gate A)
DIRECT = 1.2        # mm, pad edge to pad edge: a pin with no via spot may join a same-net pad this close on the top layer


def lane_judged(P, ic, net):
    """Is a top-layer lane of ic on net one the escape check holds to (a fine-pitch IC, CFG escape_max_pitch or less,
    and not a power-stage or poured net, whose copper may turn or widen at once)?"""
    return (pitch(ic) <= CFG["escape_max_pitch"] + 1e-6 and net not in P.big_nets
            and P.rules.get(net, ("",))[0] not in ("HighCurrent", "SwitchNode"))


def escape_lanes(P, ic):
    """The lanes of ic (KiCad mm (x0, y0, x1, y1, net), the far-end clearance trimmed) that the escape check holds
    to: gen_pcb keeps later parts off them, save parts on the lane's own net."""
    ref = ic.GetReference()
    out = []
    for (r, _pin), ln in P.lane_of.items():
        if r == ref and lane_judged(P, ic, ln[4]):
            out.append((*_trim(ln, CFG["clearance"]), ln[4]))
    return out


def escape_check(P, b, rows=None):
    """Gate A: does every connected pin of every fanned IC have a way out on the top layer (the owner 2026-11-04: "We cant
    get all the way to the last gate and find blockers that even a human cant fix. Lets make the fanout and vias an
    early priority")? A pin passes with its fan-out via, with a clear lane (no pad of another net on it, the class
    clearance kept), as a GND pin beside its exposed pad, or, with no via spot, beside a same-net pad of another part
    (DIRECT mm or less, nothing of another net between). Returns (problems, counts): problems as dicts
    {ref, pin, net, why, at (board frame)}."""
    rows = P.plan if rows is None else rows
    got = {(r["ref"], r["pin"]): r for r in rows}
    ebb = b.GetBoardEdgesBoundingBox()
    oy = TO(ebb.GetBottom())          # board frame: x from the left edge, y up from the bottom edge
    ox = TO(ebb.GetX())
    bad, n = [], dict(via=0, lane=0, gnd=0, direct=0, problems=0)
    pads = [(fp, q) for fp in b.GetFootprints() for q in fp.Pads()
            if q.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN, pcbnew.PAD_ATTRIB_PTH)]
    for ic in fan_parts(b):
        ref = ic.GetReference()
        ep = any(NN.bare(q.GetNetname()) == "GND" and min(TO(q.GetSize().x), TO(q.GetSize().y)) >= 1.0 for q in ic.Pads())
        for p in ic.Pads():
            raw = p.GetNetname()
            net = NN.bare(raw)
            if not raw or raw.startswith("unconnected-") or p.GetAttribute() not in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN):
                continue
            if abs(TO(p.GetSize().x) - TO(p.GetSize().y)) < 1e-3:
                continue                                   # the exposed pad itself
            q = p.GetPosition()
            at = [round(TO(q.x) - ox, 3), round(oy - TO(q.y), 3)]
            r = got.get((ref, p.GetNumber()))
            if r is not None and r["ok"]:
                n["via"] += 1
                continue
            if net == "GND" and ep:
                n["gnd"] += 1
                continue
            lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
            if r is not None:                              # a via was wanted and found no spot
                sh = p.GetEffectiveShape(lay)
                # a same-net pad of another part this close, or the IC's own neighbour pin on the net with its via
                # (cs_probe U39.14 CC_VDD beside pin 15's: a bridge across the pad ends)
                near = [(fp, o) for fp, o in pads if NN.bare(o.GetNetname()) == net and o.IsOnLayer(lay)
                        and (fp.GetReference() != ref or (o.GetNumber() != p.GetNumber()
                                                         and got.get((ref, o.GetNumber()), {}).get("ok")))
                        and o.GetEffectiveShape(lay).Collide(sh, MM(DIRECT))]
                if near:
                    n["direct"] += 1
                    continue
                bad.append(dict(ref=ref, pin=p.GetNumber(), net=net, at=at,
                                why="no fan-out via spot and no same-net pad within %.1f mm" % DIRECT))
                continue
            ln = P.lane_of.get((ref, p.GetNumber()))
            if ln is None or not lane_judged(P, ic, net):
                n["lane"] += 1                             # no axis, or a coarser pin that can turn: routability's
                continue
            x0, y0, x1, y1 = _trim(ln, CFG["clearance"])
            box = pcbnew.SHAPE_RECT(pcbnew.VECTOR2I(MM(x0), MM(y0)), MM(x1 - x0), MM(y1 - y0))
            hit = None
            for fp, o in pads:
                on = NN.bare(o.GetNetname())
                if (fp.GetReference() == ref and o.GetNumber() == p.GetNumber()) or (on == net and on) or not o.IsOnLayer(lay):
                    continue
                ob = o.GetBoundingBox()
                if TO(ob.GetRight()) < x0 - 0.5 or TO(ob.GetLeft()) > x1 + 0.5 or TO(ob.GetBottom()) < y0 - 0.5 or TO(ob.GetTop()) > y1 + 0.5:
                    continue
                if fp.GetReference() == ref:
                    continue                               # the lane starts between the IC's own pins
                # the lane box already carries the lead's clearance each side; another part's pad must stay off it
                if o.GetEffectiveShape(lay).Collide(box, 0):
                    hit = f"{fp.GetReference()}.{o.GetNumber()} ({on or 'no net'})"
                    break
            if hit:
                bad.append(dict(ref=ref, pin=p.GetNumber(), net=net, at=at, why=f"its top-layer lane is blocked by {hit}"))
            else:
                n["lane"] += 1
    n["problems"] = len(bad)
    return bad, n


def apply(b, rows):
    """Add the planned vias and stubs to the board, locked, in the FANOUT group. Returns the count added."""
    vd, vdrill = signal_via()
    g = None
    for gg in b.Groups():
        if gg.GetName() == GROUP:
            g = gg
    if g is None:
        g = pcbnew.PCB_GROUP(b)
        g.SetName(GROUP)
        b.Add(g)
    n = 0
    for r in rows:
        if not r["ok"]:
            continue
        net = None
        fp = b.FindFootprintByReference(r["ref"])
        for p in fp.Pads():
            if p.GetNumber() == r["pin"]:
                net = p.GetNet()
                lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
                break
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(r["via"][0]), MM(r["via"][1])))
        v.SetWidth(MM(vd))
        v.SetDrill(MM(vdrill))
        v.SetNet(net)
        v.SetLocked(True)
        b.Add(v)
        g.AddItem(v)
        for (ax, ay), (bx, by) in zip(r["path"], r["path"][1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay)))
            t.SetEnd(pcbnew.VECTOR2I(MM(bx), MM(by)))
            t.SetWidth(MM(r["width"]))
            t.SetLayer(lay)
            t.SetNet(net)
            t.SetLocked(True)
            b.Add(t)
            g.AddItem(t)
        n += 1
    return n


def in_group(item):
    g = item.GetParentGroup()
    return g is not None and g.GetName() == GROUP

def _near(a, item, r):
    """True when via a lies within r mm of item (a via, or a track segment, edge to centre)."""
    ax, ay = a.GetPosition().x / 1e6, a.GetPosition().y / 1e6
    if item.GetClass() == "PCB_VIA":
        p = item.GetPosition()
        return math.hypot(ax - p.x / 1e6, ay - p.y / 1e6) < r
    s, e = item.GetStart(), item.GetEnd()
    sx, sy, ex, ey = s.x / 1e6, s.y / 1e6, e.x / 1e6, e.y / 1e6
    dx, dy = ex - sx, ey - sy
    t = max(0.0, min(1.0, ((ax - sx) * dx + (ay - sy) * dy) / ((dx * dx + dy * dy) or 1e-12)))
    return math.hypot(ax - sx - t * dx, ay - sy - t * dy) < r + item.GetWidth() / 2e6



STUB_MIN = 0.13          # fan-out stub floor: above the boards' 0.127 mm min_connection (cs_probe gate B: 0.1 mm stubs on
                         # the CC1101's pins raised four connection_width warnings)


def widen_stubs(b, w=STUB_MIN):
    """Fan-out stubs laid narrower than w by an older gate A (cs_probe 7dd7f3f6 had 0.1 mm) go to w at gate B, where the
    copper may change; returns how many. The exact checks after them (DRC) stay the judge."""
    n = 0
    for t in b.GetTracks():
        if in_group(t) and t.GetClass() != "PCB_VIA" and t.GetWidth() < round(w * 1e6):
            t.SetWidth(round(w * 1e6))
            n += 1
    return n


def lift_near(b, x, y, r):
    """Lift (remove, keep the objects) the FANOUT vias within r mm of KiCad point (x, y), each with its pad stubs.
    Returns the lifted sets, for put_back()."""
    fan = [t for t in b.GetTracks() if in_group(t)]
    vias = [t for t in fan if t.GetClass() == "PCB_VIA" and
            math.hypot(t.GetPosition().x / 1e6 - x, t.GetPosition().y / 1e6 - y) < r]
    stubs = [t for t in fan if t.GetClass() != "PCB_VIA"]
    sets = []
    for v in vias:
        p = v.GetPosition()
        s = [v] + [t for t in stubs if t.GetNetname() == v.GetNetname() and p in (t.GetStart(), t.GetEnd())]
        g = v.GetParentGroup()
        for t in s:
            g.RemoveItem(t)
            b.Remove(t)
        sets.append((g, s))
    return sets


def put_back(b, sets, fits=None, who="", log=None):
    """Return lifted fan-out sets to the board; with fits(items) (an exact check, [] = fits) each set that no longer
    fits beside the new copper stays off and gets a line in log."""
    for g, s in sets:
        for t in s:
            b.Add(t)
            g.AddItem(t)
        if fits and fits(s):
            for t in s:
                g.RemoveItem(t)
                b.Remove(t)
            if log is not None:
                p = s[0].GetPosition()
                log.append(f"{s[0].GetNetname()} fan-out via at ({p.x / 1e6:.3f}, {p.y / 1e6:.3f}) gives way to {who}")

def yield_to(b, items, check, who, log, radius=1.0):
    """Fan-out vias only reserve room for routing: where one stops later scripted copper (a gate B pre-link or power
    trunk), that copper wins. Lift the FANOUT vias within radius mm of the new items (with their pad stubs); if check()
    then passes, put back every via the new copper can live with and drop the rest, appending a line per dropped via to
    log. Returns check()'s failures (empty = the new copper fits now), with every fan-out via back when it still fails."""
    fan = [t for t in b.GetTracks() if in_group(t)]
    vias = [t for t in fan if t.GetClass() == "PCB_VIA" and any(_near(t, it, radius) for it in items)]
    if not vias:
        return ["no fan-out via to lift"]
    stubs = [t for t in fan if t.GetClass() != "PCB_VIA"]
    sets = []
    for v in vias:
        p = v.GetPosition()
        sets.append([v] + [t for t in stubs if t.GetNetname() == v.GetNetname() and p in (t.GetStart(), t.GetEnd())])
    grp = vias[0].GetParentGroup()

    def lift(s):
        for t in s:
            grp.RemoveItem(t)
            b.Remove(t)

    def back(s):
        for t in s:
            b.Add(t)
            grp.AddItem(t)
    for s in sets:
        lift(s)
    bad = check()
    if bad:
        for s in sets:
            back(s)
        return bad
    for s in sets:
        back(s)
        if check():
            lift(s)
            p = s[0].GetPosition()
            log.append(f"{s[0].GetNetname()} fan-out via at ({p.x / 1e6:.3f}, {p.y / 1e6:.3f}) gives way to {who}")
    return []



def report(rows, out_dir, b=None, nudged=None, nudge_log=None, escapes=None):
    per = {}
    for r in rows:
        d = per.setdefault(r["ref"], dict(ref=r["ref"], fanned=0, no_spot=[]))
        if r["ok"]:
            d["fanned"] += 1
        else:
            d["no_spot"].append(f"{r['pin']} {r['net']}")
    res = dict(vias=sum(1 for r in rows if r["ok"]), pins=len(rows), no_spot=sum(1 for r in rows if not r["ok"]),
               parts=sorted(per.values(), key=lambda d: -len(d["no_spot"])), rows=rows)
    if nudged is not None:           # board frame mm (x right, y up) and degrees: parts moved out of an IC's via rows
        res["nudged"] = {r: [round(dx, 3), round(dy, 3), rot] for r, (dx, dy, rot) in sorted(nudged.items())}
        res["nudge_left"] = list(nudge_log or [])
    if escapes is not None:          # escape_check: every pin's way out on the top layer
        res["escape"] = dict(problems=escapes[0], counts=escapes[1])
    os.makedirs(out_dir, exist_ok=True)
    json.dump(res, open(os.path.join(out_dir, "fanout.json"), "w"), indent=1)
    return res


def _fixed_refs():
    """Refs of hand-placed parts (placement.PLACE): the nudge never moves them."""
    try:
        import placement as PL
        from design import ROLE
        return {ROLE.get(r, r) for r in PL.PLACE}
    except Exception:
        return set()


def _nudge_refs(b):
    """Refs of the ICs whose small neighbours the standalone run nudges: board.FANOUT_CAPS_FIRST and FANOUT_KEEP_PINNED
    roles (the ICs whose fan-out is planned round parts placed before it)."""
    try:
        from design import ROLE
    except Exception:
        ROLE = {}
    roles = set(BC.get("FANOUT_CAPS_FIRST", ())) | set(BC.get("FANOUT_KEEP_PINNED", ()))
    return {ROLE.get(r, r) for r in roles}


def board_fits(b, margin=0.1):
    """fits(fp) for a board on its own (the standalone run): the refs whose courtyards (grown by margin each) meet fp's
    on its side, and "edge" when it leaves the board."""
    ebb = b.GetBoardEdgesBoundingBox()
    ex0, ey0, ex1, ey1 = TO(ebb.GetX()), TO(ebb.GetY()), TO(ebb.GetRight()), TO(ebb.GetBottom())

    def cbox(f):
        bb = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd).BBox()
        if bb.GetWidth() == 0:
            bb = f.GetBoundingBox(False)
        return TO(bb.GetLeft()) - margin, TO(bb.GetTop()) - margin, TO(bb.GetRight()) + margin, TO(bb.GetBottom()) + margin

    def fits(fp):
        x0, y0, x1, y1 = cbox(fp)
        out = [] if (ex0 + 0.4 <= x0 and x1 <= ex1 - 0.4 and ey0 + 0.4 <= y0 and y1 <= ey1 - 0.4) else ["edge"]
        for f in b.GetFootprints():
            if f.GetReference() == fp.GetReference() or f.IsFlipped() != fp.IsFlipped():
                continue
            a0, b0, a1, b1 = cbox(f)
            if x0 < a1 and a0 < x1 and y0 < b1 and b0 < y1:
                out.append(f.GetReference())
        return out
    return fits


def board_move(fp, dx, dy, rot=0):
    if dx or dy:
        fp.Move(pcbnew.VECTOR2I(MM(dx), MM(dy)))
    if rot:
        fp.SetOrientationDegrees((fp.GetOrientationDegrees() + rot) % 360)
    fp.BuildCourtyardCaches()


def main():
    import argparse
    from kio import load_board, save_board
    ap = argparse.ArgumentParser()
    ap.add_argument("pcb")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--fresh", action="store_true", help="drop the board's FANOUT group first and plan it again")
    ap.add_argument("--nudge", nargs="?", const="auto", default=None,
                    help="move small parts out of these ICs' fan-out (refs, comma-separated; default: the board's "
                         "FANOUT_CAPS_FIRST and FANOUT_KEEP_PINNED ICs; 'all': every fanned IC)")
    a = ap.parse_args()
    b = load_board(a.pcb)
    if a.fresh:
        gone = [t for t in b.GetTracks() if in_group(t)]
        for t in gone:
            b.Delete(t)
        print(f"fan-out: {len(gone)} FANOUT vias and stubs dropped, planned again")
    P = Planner(b)
    parts = sorted(fan_parts(b), key=lambda f: -len(list(f.Pads())))
    nudge_set = set()
    if a.nudge == "all":
        nudge_set = {f.GetReference() for f in parts}
    elif a.nudge == "auto":
        nudge_set = _nudge_refs(b)
    elif a.nudge:
        nudge_set = set(a.nudge.split(","))
    fixed = _fixed_refs()
    fits = board_fits(b)
    moved, nlog = {}, []
    rows = []
    for fp in parts:
        if fp.GetReference() in nudge_set:
            movable = {f.GetReference() for f in b.GetFootprints()} - fixed
            ring = ring_parts(fp, b.GetFootprints(), movable=movable)
            push = [f for f in b.GetFootprints() if f.GetReference() in movable and len(list(f.Pads())) <= NUDGE["pads"]]
            m = nudge(P, fp, ring, None, fits, board_move, nlog, pushable=push)
            moved.update(m)
            print(f"nudge {fp.GetReference()}: {len(m)} small parts moved out of its fan-out ({len(ring)} beside it)"
                  + "".join(f"\n  {r} by ({dx:+.2f}, {-dy:+.2f}) mm (board frame)" + (f", turned {rot}" if rot else "")
                            for r, (dx, dy, rot) in sorted(m.items())))
        rows += P.fan(fp)
    for line in nlog:
        print("  NUDGE LEFT", line)
    out = a.out or os.path.join(os.environ.get("PCB_PROJECT", "."), "gateA")
    res = report(rows, out, b, nudged={r: (dx, -dy, rot) for r, (dx, dy, rot) in moved.items()} if a.nudge else None,
                 nudge_log=nlog, escapes=escape_check(P, b, rows))
    e = res["escape"]
    print(f"escape check: {e['counts']['via']} pins by via, {e['counts']['lane']} by a top-layer lane, "
          f"{e['counts']['gnd']} GND to the exposed pad, {e['counts']['direct']} to a same-net pad beside them; "
          f"{e['counts']['problems']} with no way out" + "".join(f"\n  NO ESCAPE {x['ref']}.{x['pin']} {x['net']} at "
                                                              f"{x['at']}: {x['why']}" for x in e["problems"]))
    print(f"fan-out: {res['vias']} vias for {res['pins']} IC signal pins on {len(res['parts'])} parts; "
          f"{res['no_spot']} pins without a spot")
    for d in res["parts"]:
        if d["no_spot"]:
            print(f"  {d['ref']}: {d['fanned']} fanned, NO SPOT {len(d['no_spot'])}: {', '.join(d['no_spot'][:12])}")
    if a.apply:
        n = apply(b, rows)
        save_board(a.pcb, b)
        print(f"  {n} fan-out vias and stubs added to {a.pcb}, locked, group {GROUP}")
    return 1 if res["escape"]["counts"]["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
