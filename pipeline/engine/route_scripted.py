"""Routing stage 1 (playbook docs/08 section 6): the RF, crystal and switch-node nets are scripted, not autorouted.
Each open pair of these nets is joined on the copper side of its own parts (L1 for top parts, L6 for the bottom nRF
block) by the grid A* from power_join.py with vias disabled, at the net class width. Nothing else is touched; the
copper from gate B (power) and from this stage is locked before the autorouter runs. Run with KiCad's python after
run_gate_b.sh; runs its own DRC between rounds.

The nRF54 DC/DC block (list 7 item 10.4, the reviewer's block E) is routed first, by dcdc():
  NRF_DCC   the switch node stays on L1 (over the L2 GND) from U33 pin 43 to L11 pad 1, no via; if it does not route at
            the margin (class clearance + 0.02 mm), it goes inner: a via at the pin 43 tip, L3 (In2.Cu) over L2, a via
            beside L11 pad 1 (and the reason is printed)
  NRF_DECD  pin 44 -> C120 on L1, a via at the pin 44 tip, L3 to a via beside L11 pad 2, L1 on to FB2
  NRF_DECA  pin 46 -> C121 on L1, a via at the pin 46 tip, L3 to a via beside FB2 and to a via beside the DECA-DECRF
            pair (L12/C122)
  vias 0.45/0.2 mm (FinePitch class), clearances from the .kicad_pro classes + 0.02 mm, the board's hole-to-hole rule
  + 0.02 mm, no via in a pad, checked exactly with KiCad's shapes (power_patch.exact_violations).
A switch-node pair the A* cannot start in round 1 (a part inside the pin's EXIT lead: SW_5V at U7 pin 5, C25 0.855 mm
past the tip, list 8 item 1) gets pin_row_link(): a pin-width lead along the lane, then the class width at a right angle
to the other end, checked exactly at class clearance + 0.02 mm (the board rule + margin, as dcdc()).
A scripted net left open fails the run (exit 1, list 7 item 10.5): run_gate_b.sh stops there.

Without pcbnew (system python) only the net lists are importable: gate_b_summary.py fails gate B on any of them open."""
import json
import math
import os
import re
import subprocess
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
try:
    import pcbnew
except ImportError:          # system python (gate_b_summary.py): the net lists below only
    pcbnew = None
import placement as PL
import netnames as NN

# net -> (track width, clearance). RF lines 0.16 mm = 50 Ohm on L1 over L2 (and on L6 over the L5 RF ground island)
RF = {NN.bare(n) for n in PL.NETCLASSES.get("RF50", {}).get("nets", [])} | set(BC.get("SCRIPTED_RF_EXTRA", ()))
XTAL = set(BC.get("SCRIPTED_XTAL", ()))      # board.py: crystal nets, scripted on the parts' side
SW = {NN.bare(n) for n in PL.NETCLASSES.get("SwitchNode", {}).get("nets", [])}
DCDC = set(BC.get("SCRIPTED_DCDC", ()))      # board.py: an nRF54 DC/DC block's nets (dcdc())
# board.py: {net: inner layer} for a scripted pair that may hop to that layer through a via pair (cs_obd: each CAN
# controller's OSC2 pin sits below OSC1 while its crystal's OSC2 pad and load cap sit above, so the lines must cross)
VIA_HOP = dict(BC.get("SCRIPTED_VIA_HOP", {}))
RULES = [(RF, 0.16, 0.2), (XTAL, 0.15, 0.2), (SW, 0.5, 0.2), (DCDC, 0.2, 0.15)]
FALLBACK = {0.5: 0.3, 0.16: 0.13, 0.15: 0.13, 0.2: 0.1}     # a pair that does not fit at its width is retried once, narrower


def scripted_nets(board_nets=None):
    """Every net this stage routes (bare names). With board_nets, only those on the board (cs_io has none of them)."""
    out = set().union(*(nets for nets, w, c in RULES))
    return out if board_nets is None else out & {NN.bare(n) for n in board_nets}


if pcbnew is not None:
    from kio import load_board, save_board
    import power_join as PJ
    import power_patch as PP
    import bodies as BD
    PP.ESCAPE = False          # signal routing: escape channels are for the power stage only
    PP.STRAIGHTEN = PJ.STRAIGHTEN = False     # list 13: the scripted nets' routes stay as the A* lays them (the tidy is for power)
    CLI = PJ.CLI
    TO = pcbnew.ToMM

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PCB = os.environ.get("PCB_FILE") or os.path.join(PRJ, f"{BC.NAME}.kicad_pcb")   # PCB_FILE: a scratch copy (gate A's
# link trial), its .kicad_pro / .kicad_dru beside it; then the leads list goes beside it too
OUT = os.path.dirname(PCB) if os.environ.get("PCB_FILE") else os.path.join(PRJ, "gateB")


def rule(net):
    for nets, w, c in RULES:
        if NN.bare(net) in nets:
            return w, c
    return None


def drc():
    """DRC of a copy with only the scripted nets on their nets (power_patch.drc_nets): the full board's unconnected list
    stops at 499 items, and before the plane fan-out ~350 of them are GND pads - the scripted pairs were cut off."""
    tmp = os.path.join(OUT if os.environ.get("PCB_FILE") else os.path.join(PRJ, "route"), "_scr_drc.json")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    j = PP.drc_nets(PCB, scripted_nets(), tmp)
    os.remove(tmp)
    return j


def pairs(j):
    out = []
    for u in j.get("unconnected_items", []):
        its = u["items"]
        m = re.search(r"\[([^\]]*)\]", its[0]["description"])
        net = NN.bare(m.group(1)) if m else ""   # the bare name everywhere (list 5 item 7)
        if rule(net) and len(its) == 2:
            out.append((net, [(i["pos"]["x"], i["pos"]["y"], i["description"]) for i in its]))
    return out


def pour_shapes(b, grow=0.3):
    """The filled copper of the small L1/L6 power pours from gate B, grown by track half-width + clearance:
    [(layer, net, ('poly', pts))] for power_join.EXTRA."""
    out = []
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetLayer() not in (pcbnew.F_Cu, pcbnew.B_Cu):
            continue
        ps = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(z.GetLayer()))
        ps.Inflate(pcbnew.FromMM(grow), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, pcbnew.FromMM(0.01))
        for k in range(ps.OutlineCount()):
            o = ps.Outline(k)
            pts = [(TO(o.CPoint(i).x), TO(o.CPoint(i).y)) for i in range(o.PointCount())]
            if len(pts) >= 3:
                out.append((z.GetLayer(), NN.bare(z.GetNetname()), ("poly", pts)))   # power_join compares bare names
    return out


def side(desc):
    return pcbnew.B_Cu if ("_Bottom" in desc or "B.Cu" in desc) else pcbnew.F_Cu


def escape_stubs(b):
    """A straight stub out of every scripted IC pin, through its escape channel (escapes.py, kept clear by gate B), so
    the first-routed pin of a fine-pitch pair (RF_P/RF_N, XOSC) never runs across its neighbour's exit. The stub starts
    inside the pin (list 7: one starting exactly on the pad edge was not connected to it - NRF_ANT stayed open) and is
    kept only if it passes the exact check (class clearances, holes, rule areas)."""
    from escapes import escape_boxes, ESC_LEN
    made = 0
    pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
    for x0, y0, x1, y1, net, lay in escape_boxes(b):
        r = rule(net)
        if not r or net in DCDC:            # the DC/DC pins are routed by dcdc()
            continue
        w = min(r[0], 0.2)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        horiz = (x1 - x0) > (y1 - y0)
        a, c = ((x0, cy), (x1, cy)) if horiz else ((cx, y0), (cx, y1))
        # which end touches the pin: the one on a pad of this net on the IC (5+ pads, as escapes.py); a part at the far
        # end of the strip (L13 at the end of U33 pin 34's) must not turn the stub round (list 7: NRF_ANT stayed open)
        near, pin = None, None
        for p in pads:
            if NN.bare(p.GetNetname()) != net or len(p.GetParentFootprint().Pads()) < 5:
                continue
            for s, f in ((a, c), (c, a)):
                if p.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(s[0]), pcbnew.FromMM(s[1])), pcbnew.FromMM(0.02)):
                    near, pin = (s, f), p
        if not near:
            continue
        # a pin a pre-link already leads out needs no stub: it would lie inside the pre-link's copper as a second,
        # thinner patch (cs_rad 2026-11-02: 0.2 mm stubs inside the TPS63020 switch node's 0.4 mm L2 leads)
        if any(t.GetClass() == "PCB_TRACK" and NN.bare(t.GetNetname()) == net and t.GetLayer() in lay
               and (pin.HitTest(t.GetStart()) or pin.HitTest(t.GetEnd())) for t in b.GetTracks()):
            continue
        (sx, sy), (fx, fy) = near
        # start inside the pin: halfway between its edge and its centre, on the escape axis
        px, py = TO(pin.GetPosition().x), TO(pin.GetPosition().y)
        if horiz:
            sx = (sx + px) / 2
        else:
            sy = (sy + py) / 2
        layer = next(iter(lay))
        ni = NN.find(b, net)
        for length in (0.6, 0.45, 0.3):              # longest stub that passes the exact check
            k = length / ESC_LEN
            ex, ey = near[0][0] + (fx - near[0][0]) * k, near[0][1] + (fy - near[0][1]) * k
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(sx), pcbnew.FromMM(sy)))
            t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(ex), pcbnew.FromMM(ey)))
            t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(layer); t.SetNet(ni); b.Add(t)
            if not PP.exact_violations(b, [t], net):           # class clearances + margin, holes, rule areas
                made += 1
                break
            b.Delete(t)
    return made


EXIT = 0.6        # mm from a pin's tip along its escape lane: where a scripted join starts (the escape stub's length)


def exits(b):
    """{net: [(pin centre, pin box, lane near point, lane far point)]} for every scripted IC pin with an escape lane
    (escapes.py: SMD pins of footprints with 5+ pads)."""
    from escapes import escape_boxes
    pads = [p for fp in b.GetFootprints() if len(fp.Pads()) >= 5 for p in fp.Pads()]
    out = {}
    for x0, y0, x1, y1, net, lay in escape_boxes(b):
        if not rule(net):
            continue
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        a, c = ((x0, cy), (x1, cy)) if (x1 - x0) > (y1 - y0) else ((cx, y0), (cx, y1))
        for p in pads:
            if NN.bare(p.GetNetname()) != net:
                continue
            for s, f in ((a, c), (c, a)):
                if p.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(s[0]), pcbnew.FromMM(s[1])), pcbnew.FromMM(0.02)):
                    out.setdefault(net, []).append((_xy(p), _bbox(p), s, f))
    return out


def pin_exit(ex, net, end):
    """A pair end on a scripted IC pin (or on its escape stub) -> (the lane exit EXIT mm out of the pin, the pin centre
    for the lead-in, the lead width); else (end, None, None). The A* starts outside the 0.4/0.5 mm pitch row: inside it
    the raster margins close every exit (list 7: BB_L1/BB_L2, CHG_SW, SW_5V, CC_RF_P/N stayed open)."""
    from escapes import ESC_LEN
    x, y, d = end
    for (px, py), (bx0, by0, bx1, by1), s, f in ex.get(net, []):
        lane = (min(s[0], f[0]) - 0.1 <= x <= max(s[0], f[0]) + 0.1 and min(s[1], f[1]) - 0.1 <= y <= max(s[1], f[1]) + 0.1)
        if (bx0 - 0.01 <= x <= bx1 + 0.01 and by0 - 0.01 <= y <= by1 + 0.01) or lane:
            k = EXIT / ESC_LEN
            w = min(rule(net)[0], 0.2, min(bx1 - bx0, by1 - by0) * 0.8)    # no wider than the pin (a 0.25 mm QFN pin: 0.2)
            return (s[0] + (f[0] - s[0]) * k, s[1] + (f[1] - s[1]) * k, d), (px, py), w
    return end, None, None


# TPS61023 output loop (list 9 item 14, the review session's call under the owner's no-cards instruction): SW_5V runs between
# U7 pin 4 and C25 pad 2, so the output cap's GND closes through L2: a GND via right at each of the two pads, toward the
# spots the review named (KiCad mm, below the pads, either side of the SW_5V track). (role, pad, toward)
BOOST_GND_VIAS = list(BC.get("BOOST_GND_VIAS", []))   # board.py: (role, pad, (x, y) toward)
BOOST_GND_STUBS = (0.5, 0.4, 0.3, 0.2)     # list 12 item 14: the pad-to-via stub, widest that passes
BOOST_GND_SIZES = ((0.6, 0.3), (0.55, 0.3), (0.45, 0.3 if float(BC.get("VIA_MIN_HOLE", 0) or 0) > 0.2 else 0.2))   # largest first (the last is DC_VIA): U7.4 returns 1.67 A
                                                           # (POWER_BUDGET 8.11)


def boost_gnd_vias(b, boxes):
    """A GND via beside U7 pin 4 and beside C25 pad 2 (side_via: no via in pad, exact check, a short L1 stub). Returns
    report lines; a pad without its via stops the run (the loop would close through the plane far from the cell)."""
    try:
        from design import ROLE
    except ImportError:
        return []
    out = []
    for role, num, toward in BOOST_GND_VIAS:
        if role not in ROLE:
            continue                      # cs_io has no TPS61023
        fp = b.FindFootprintByReference(ROLE[role])
        pad = next(p for p in fp.Pads() if p.GetNumber() == num)
        have = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == "GND"
                and _box_d(*_xy(t), _bbox(pad)) <= DC_VIA[0] / 2 + 0.6]
        if have:
            out.append(f"{ROLE[role]}.{num}: GND via already at ({_xy(have[0])[0]:.2f}, {_xy(have[0])[1]:.2f})")
            continue
        v = None
        for size in BOOST_GND_SIZES:          # list 11: the return path's power gate put 0.97-1.07 A through a 0.45/0.2
            v = side_via(b, "GND", pad, boxes, toward=toward, reach=1.0, size=size, widths=BOOST_GND_STUBS)
            if v is not None:
                break
        if v is None:
            raise SystemExit(f"route_scripted: no GND via fits beside {ROLE[role]}.{num} (TPS61023 output loop, list 9 "
                             f"item 14)")
        x, y = _xy(v)
        out.append(f"{ROLE[role]}.{num}: GND via {pcbnew.ToMM(v.GetWidth(pcbnew.F_Cu)):.2f}/{pcbnew.ToMM(v.GetDrillValue()):.2f} at ({x:.2f}, "
                   f"{y:.2f}), {math.hypot(x - toward[0], y - toward[1]):.2f} mm from the named spot")
    return out


LEADS = {}          # track uuid -> (net, pin centre, lead width before, after): gateB/scripted_leads.json (list 9 item 8)


def widen_leads(b, net, centres, boxes, w_max):
    """List 9 item 8: a switch node's lead out of its pin (pin_exit / pin_row_link: a fixed 0.2 mm, or 0.8 x the pin)
    becomes the widest that passes the exact check, up to the class width, in 0.01 mm steps (SW_5V allows about 0.31 mm
    between U7 pins 4 and 6). Tracks of `net` with an end on one of the pin `centres` are leads."""
    for t in b.GetTracks():
        if t.GetClass() != "PCB_TRACK" or NN.bare(t.GetNetname()) != net:
            continue
        ends = [(TO(t.GetStart().x), TO(t.GetStart().y)), (TO(t.GetEnd().x), TO(t.GetEnd().y))]
        hit = next(((cx, cy) for cx, cy in centres for ex_, ey_ in ends if abs(cx - ex_) < 0.005 and abs(cy - ey_) < 0.005), None)
        if hit is None:
            continue
        key = t.m_Uuid.AsString()
        if key in LEADS:              # a later join at the same pin: this lead is already done
            continue
        w0 = TO(t.GetWidth())
        best = w0
        for k in range(int(round(w_max * 100)), int(round(w0 * 100)), -1):
            t.SetWidth(pcbnew.FromMM(k / 100))
            if not _ok(b, [t], net, boxes):
                best = k / 100
                break
        t.SetWidth(pcbnew.FromMM(best))
        LEADS[key] = (net, (round(hit[0], 3), round(hit[1], 3)), round(w0, 3), best)


def two_layer(b, net, a, c, keep, layers=(pcbnew.F_Cu, pcbnew.B_Cu)):
    """Last resort for a switch-node pair one layer cannot carry (list 9 F: CHG_SW's bootstrap leg to C14.2, walled off
    by the charger's VBUS and PMID links): the same A* on L1 and L6 with the class via, a via costing 3 mm of track.
    A board's SCRIPTED_VIA_HOP pairs use their own side and the inner layer named there."""
    lays, cost, vd = PJ.LAYERS, PJ.VIA_COST, (PJ.VIA_D, PJ.VIA_DRILL)
    PJ.LAYERS, PJ.VIA_COST = layers, 30
    PJ.VIA_D, PJ.VIA_DRILL = DC_VIA
    try:
        ok = PJ.join(b, net, a, c, keep)
    finally:
        PJ.LAYERS, PJ.VIA_COST = lays, cost
        PJ.VIA_D, PJ.VIA_DRILL = vd
    if ok:
        print(f"   {net}: joined on two layers (via pair) {a[2][:28]} -> {c[2][:28]}")
    return ok


def pin_row_link(b, net, a, c, ex, boxes):
    """Fallback for a switch-node pair the A* cannot start (list 8 item 1: SW_5V, U7 pin 5, where C25 sits 0.855 mm past
    the pin's tip, inside the EXIT lead): a lead at the pin's width out along its escape lane, then the class width at a
    right angle to the other end's centre line and on to that end. Lead lengths 0.25-0.6 mm past the tip are tried and
    the middle of the passing ones kept; every candidate is checked exactly (KiCad shapes, class clearance + 0.02 mm, rule
    areas, keep-out boxes). Returns True when one is kept."""
    w = rule(net)[0]
    for (px, py), (bx0, by0, bx1, by1), s, f in ex.get(net, []):
        for end, other in ((a, c), (c, a)):
            x, y = end[0], end[1]
            lane = (min(s[0], f[0]) - 0.1 <= x <= max(s[0], f[0]) + 0.1 and min(s[1], f[1]) - 0.1 <= y <= max(s[1], f[1]) + 0.1)
            if not ((bx0 - 0.01 <= x <= bx1 + 0.01 and by0 - 0.01 <= y <= by1 + 0.01) or lane):
                continue
            n = math.hypot(f[0] - s[0], f[1] - s[1])
            dx, dy = (f[0] - s[0]) / n, (f[1] - s[1]) / n
            wn = min(w, 0.2, min(bx1 - bx0, by1 - by0) * 0.8)            # the lead: no wider than the pin (pin_exit)
            lay = side(end[2])
            ok = []
            for k in range(51, 121):                                    # 0.255-0.600 mm past the tip
                L = k * 0.005
                kx, ky = s[0] + dx * L, s[1] + dy * L
                turn = (kx, other[1]) if abs(dx) > abs(dy) else (other[0], ky)   # at a right angle, to the other end's line
                its = [_track(b, net, (px, py), (kx, ky), wn, lay), _track(b, net, (kx, ky), turn, w, lay)]
                if math.hypot(turn[0] - other[0], turn[1] - other[1]) > 0.001:
                    its.append(_track(b, net, turn, (other[0], other[1]), w, lay))
                if not _ok(b, its, net, boxes):
                    ok.append(L)
                for it in its:
                    b.Delete(it)
            if not ok:
                continue
            L = ok[len(ok) // 2]
            kx, ky = s[0] + dx * L, s[1] + dy * L
            turn = (kx, other[1]) if abs(dx) > abs(dy) else (other[0], ky)
            its = [_track(b, net, (px, py), (kx, ky), wn, lay), _track(b, net, (kx, ky), turn, w, lay)]
            if math.hypot(turn[0] - other[0], turn[1] - other[1]) > 0.001:
                its.append(_track(b, net, turn, (other[0], other[1]), w, lay))
            if _keep_or_drop(b, its, net, boxes):
                continue
            print(f"    {net}: pin-row link, lead {wn:.2f} mm for {L:.3f} mm past the tip ({len(ok)} lead lengths pass), "
                  f"then {w:.2f} mm")
            return True
    return False


# ------------------------------------------------------------------------------------------------ nRF54 DC/DC (dcdc)
import vias                                 # noqa: E402  fit(): no via under the board's VIA_MIN_HOLE
DC_VIA = vias.fit(0.45, 0.2)       # FinePitch class via
DC_W = (0.2, 0.15, 0.1)           # DC/DC track widths, widest first (FinePitch class minimum 0.1). List 11: 0.127 (the
                                  # board's minimum connection width) tried before 0.1 took NRF_DECD's way past C120, so
                                  # NRF_DCC stays 0.1 and its warnings are listed (placement.ACCEPTED_WARNINGS)


def _clr(net):
    return lambda n: max(0.15, PP.pair_clearance(net, n) + PP.MARGIN)


def _pad(fp, net):
    return next(p for p in fp.Pads() if NN.bare(p.GetNetname()) == net and p.IsOnLayer(pcbnew.F_Cu))


def _xy(it):
    return TO(it.GetPosition().x), TO(it.GetPosition().y)


def _bbox(p):
    bb = p.GetBoundingBox()
    return TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())


def _track(b, net, a, c, w, layer=None):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
    t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(c[0]), pcbnew.FromMM(c[1])))
    t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(pcbnew.F_Cu if layer is None else layer); t.SetNet(NN.find(b, net))
    b.Add(t)
    return t


def _via(b, net, x, y, size=None):
    d, h = size or PP.signal_via(net) or DC_VIA
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    v.SetWidth(pcbnew.FromMM(d)); v.SetDrill(pcbnew.FromMM(h)); v.SetNet(NN.find(b, net))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    b.Add(v)
    return v


def _ok(b, items, net, boxes, via_pad_margin=None):
    """Exact check of new copper: KiCad shapes (power_patch.exact_violations) + the placement keep-out boxes."""
    bad = PP.exact_violations(b, items, net, clearance=_clr(net), via_pad_margin=via_pad_margin)
    allowed = {}
    for it in items:
        if bad:
            break
        for x0, y0, x1, y1, lays, no_tr, no_via, allow, kind in boxes:
            if allow:                                    # a box's allowed pads' own net (list 11 item 21)
                if not allowed:
                    allowed.update({(p.GetParentFootprint().GetReference(), p.GetNumber()): NN.bare(p.GetNetname())
                                    for fp in b.GetFootprints() for p in fp.Pads()})
                if NN.bare(net) in {allowed.get(a) for a in allow}:
                    continue
            if it.GetClass() == "PCB_VIA":
                x, y = _xy(it)                                    # the via's own diameter (list 12 item 26)
                if no_via and PP._seg_rect(x, y, x, y, x0, y0, x1, y1) < pcbnew.ToMM(it.GetWidth(pcbnew.F_Cu)) / 2:
                    bad = [f"via in a keep-out box at ({x:.2f}, {y:.2f})"]
            elif no_tr and it.GetLayer() in lays and PP._seg_rect(
                    TO(it.GetStart().x), TO(it.GetStart().y), TO(it.GetEnd().x), TO(it.GetEnd().y), x0, y0, x1, y1) < TO(it.GetWidth()) / 2:
                bad = ["track in a keep-out box"]
    return bad


def _keep_or_drop(b, items, net, boxes, via_pad_margin=None):
    bad = _ok(b, items, net, boxes, via_pad_margin)
    if bad:
        for it in items:
            b.Delete(it)
    return bad


def link(b, net, pa, pb, boxes):
    """A straight L1 track between two pads' centres at the widest DC_W width that passes the exact check."""
    for w in DC_W:
        t = _track(b, net, _xy(pa), _xy(pb), w)
        if not _keep_or_drop(b, [t], net, boxes):
            return t
    return None


MAX_TRIES = 600                   # exact checks per via search (nearest spots first)
# list 11: a new via keeps power_patch.VIA_PAD_MARGIN (0.05 mm) from its own net's pads, except the nRF54 DC/DC's two
# pin-tip vias (pin 44 -> C120, pin 46 -> C121): the gap between the pin tip and the cap pad is 0.49 mm for the board's
# 0.45 mm minimum via, so each via keeps 0.02 mm off both pads (touching neither). Any other spot takes the only L1 lane
# of NRF_DCC (east of C120) or NRF_XL1 (west of C121), tried in list 11; a full 0.05 mm needs C120/C121 0.06 mm further
# from U33 (gate A, rev B: REV_B_WISHLIST.md, the escape check's accepted open of list 8 item 3). Recorded in
# docs/DECISIONS.md and GATE_B_REVIEW.md
TIP_VIA_PAD_MARGIN = 0.02


def _drills(b, net, x, y, reach):
    """Pre-filter data round (x, y): (drill discs [(x, y, r)], same-net pad boxes, other-net pad boxes), KiCad mm."""
    drills, own, other = [], [], []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            bx = _bbox(p)
            if bx[2] < x - reach or bx[0] > x + reach or bx[3] < y - reach or bx[1] > y + reach:
                continue
            if p.HasHole():
                drills.append((*_xy(p), TO(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2))
            if p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu):
                (own if NN.bare(p.GetNetname()) == net else other).append(bx)
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vx, vy = _xy(t)
            if abs(vx - x) < reach and abs(vy - y) < reach:
                drills.append((vx, vy, TO(t.GetDrillValue()) / 2))
    return drills, own, other


def _box_d(x, y, bx):
    return math.hypot(x - min(max(x, bx[0]), bx[2]), y - min(max(y, bx[1]), bx[3]))


def _plausible(x, y, pre, size=None):
    """Cheap rejects before the exact check: hole to hole (exact for round drills), a via over a pad of its own net,
    deep inside another net's pad box (pad corners are rounded: the exact check decides near them)."""
    size = size or DC_VIA
    r = size[0] / 2
    drills, own, other = pre
    gap = PP.hole_gap()
    if any(math.hypot(x - hx, y - hy) < size[1] / 2 + hr + gap for hx, hy, hr in drills):
        return False
    if any(_box_d(x, y, bx) < r + 0.01 for bx in own):
        return False
    return not any(_box_d(x, y, bx) < r * 0.5 for bx in other)


def tip_via(b, net, pin, cap, boxes):
    """A via on the straight pin -> cap track, in the gap between the pin's tip and the cap pad (touching neither: no
    via in pad). Spots on a 0.005 mm raster round the gap's middle, nearest first, each checked exactly."""
    (ax, ay), (cx, cy) = _xy(pin), _xy(cap)
    L = math.hypot(cx - ax, cy - ay)
    ux, uy = (cx - ax) / L, (cy - ay) / L
    pb, cb = _bbox(pin), _bbox(cap)
    ts = [k * 0.005 for k in range(int(L / 0.005) + 1)]

    def on(bx, t):
        x, y = ax + ux * t, ay + uy * t
        return bx[0] - 1e-9 <= x <= bx[2] + 1e-9 and bx[1] - 1e-9 <= y <= bx[3] + 1e-9
    tp, tc = [t for t in ts if on(pb, t)], [t for t in ts if on(cb, t)]
    if not tp or not tc:
        return None
    mid = (max(tp) + min(tc)) / 2              # the middle of the gap between the pin tip and the cap pad
    pre = _drills(b, net, ax + ux * mid, ay + uy * mid, 2.0)
    cands = sorted((abs(k) + abs(s), ax + ux * (mid + k * 0.005) - uy * s * 0.005, ay + uy * (mid + k * 0.005) + ux * s * 0.005)
                   for k in range(-12, 13) for s in range(-10, 11))
    tries = 0
    for _, x, y in cands:
        if not _plausible(x, y, pre):
            continue
        v = _via(b, net, x, y)
        if not _keep_or_drop(b, [v], net, boxes, TIP_VIA_PAD_MARGIN):
            return v
        tries += 1
        if tries >= MAX_TRIES:
            break
    return None


def side_via(b, net, pad, boxes, toward=None, away=None, reach=1.2, size=None, widths=None):
    """A via beside `pad` (touching it not: no via in pad), joined by a straight L1 track from the pad centre; spots on
    a 0.025 mm raster within `reach` mm of the pad edge, nearest first (ties: nearer `toward`, or further from `away`),
    checked exactly with the track (widest DC_W width that passes, or of `widths`); `size` (diameter, drill) instead of
    DC_VIA."""
    x0, y0, x1, y1 = _bbox(pad)
    px, py = _xy(pad)
    r = (size or DC_VIA)[0] / 2
    nx, ny = int((x1 - x0 + 2 * (r + reach)) / 0.025) + 1, int((y1 - y0 + 2 * (r + reach)) / 0.025) + 1
    cands = []
    for i in range(nx):
        for j in range(ny):
            x, y = x0 - r - reach + i * 0.025, y0 - r - reach + j * 0.025
            d = _box_d(x, y, (x0, y0, x1, y1))
            if r + 0.05 <= d <= r + reach:
                tie = math.hypot(x - toward[0], y - toward[1]) if toward else \
                    -math.hypot(x - away[0], y - away[1]) if away else 0
                cands.append((round(d, 1), tie, x, y))
    pre = _drills(b, net, px, py, reach + 2.0)
    tries = 0
    for _, _, x, y in sorted(cands):
        if not _plausible(x, y, pre, size):
            continue
        tries += 1
        if tries > MAX_TRIES:
            break
        v = _via(b, net, x, y, size)
        if _keep_or_drop(b, [v], net, boxes):
            continue
        for w in widths or DC_W:
            t = _track(b, net, (px, py), (x, y), w)
            if not _keep_or_drop(b, [t], net, boxes):
                return v
        b.Delete(v)
    return None


def inner(b, net, va, vb, keep, layer):
    """An inner-layer (L3) track between two vias of `net`: power_join's grid A* on that one layer, class clearances +
    margin, checked exactly; widest DC_W width that routes."""
    a = (*_xy(va), f"Via [{net}] on inner")
    c = (*_xy(vb), f"Via [{net}] on inner")
    for w in DC_W:
        PJ.W, PJ.CLR, PJ.LAYERS, PJ.VIA_COST, PJ.STEP, PJ.NEAR, PJ.EXTRA = w, 0.15, (layer, layer), 1e9, 0.05, {}, []
        if PJ.join(b, net, a, c, keep):
            return True
    return False


def dcdc(b, keep, report):
    """List 7 item 10.4 (reviewer's block E): route the nRF54 DC/DC nets (see the module docstring). Appends what it
    did to `report`; leaves what it could not do to the generic rounds (they report it open)."""
    from design import ROLE
    need = ("u_nrf", "l_nrf_dcdc", "c_nrf_decd", "fb_nrf_deca", "c_nrf_deca", "l_nrf_decrf", "c_nrf_decrf")
    if not all(r in ROLE for r in need):
        return
    fp = {r: b.FindFootprintByReference(ROLE[r]) for r in need}
    boxes = [k for k in PP.keepouts(b) if k[8] == "box"]
    inner_layer = PP.stack()["inner_signal"][0]            # L3 (In2.Cu) on the 6-layer stack
    U, Lx = fp["u_nrf"], fp["l_nrf_dcdc"]
    pin_dcc, pin_decd, pin_deca = _pad(U, "NRF_DCC"), _pad(U, "NRF_DECD"), _pad(U, "NRF_DECA")
    l_dcc, l_decd = _pad(Lx, "NRF_DCC"), _pad(Lx, "NRF_DECD")
    c_decd, c_deca = _pad(fp["c_nrf_decd"], "NRF_DECD"), _pad(fp["c_nrf_deca"], "NRF_DECA")
    fb_decd, fb_deca = _pad(fp["fb_nrf_deca"], "NRF_DECD"), _pad(fp["fb_nrf_deca"], "NRF_DECA")
    pair = [_pad(fp["l_nrf_decrf"], "NRF_DECA"), _pad(fp["c_nrf_decrf"], "NRF_DECA")]
    ux, uy = _xy(U)
    where = lambda v: f"({_xy(v)[0]:.2f}, {_xy(v)[1]:.2f})"
    # 1. the two pin-tip vias first (the tightest spots: 0.04 mm of play between pin tip and cap pad): pin 44 -> C120 and
    #    pin 46 -> C121 on L1, a via on each link in the gap
    #    (list 11: at TIP_VIA_PAD_MARGIN from their own pads, not the 0.05 mm every other new via keeps)
    tips = {}
    for net, pin, cap, num in (("NRF_DECD", pin_decd, c_decd, 44), ("NRF_DECA", pin_deca, c_deca, 46)):
        t = link(b, net, pin, cap, boxes)
        tips[net] = tip_via(b, net, pin, cap, boxes) if t else None
        report.append(f"{net}: pin {num} -> {cap.GetParentFootprint().GetReference()} on L1"
                      + (f", via at the pin tip {where(tips[net])} ({TIP_VIA_PAD_MARGIN} mm off both pads)" if tips[net]
                         else ", NO via spot at the pin tip" if t else " NOT made"))
    # 2. NRF_DCC on L1, pin 43 -> L11 pad 1, no via; a 0.025 mm raster for the 0.4 mm pitch, class clearances + 0.02
    a, c = (*_xy(pin_dcc), "Pad [NRF_DCC] on F.Cu"), (*_xy(l_dcc), "Pad [NRF_DCC] on F.Cu")
    ok = False
    for w in DC_W:
        PJ.W, PJ.CLR, PJ.LAYERS, PJ.VIA_COST, PJ.STEP, PJ.NEAR, PJ.EXTRA = w, 0.15, (pcbnew.F_Cu, pcbnew.F_Cu), 1e9, 0.025, {}, []
        if PJ.join(b, "NRF_DCC", a, c, keep + boxes):
            report.append(f"NRF_DCC on L1, {w} mm, no via (pin 43 -> {l_dcc.GetParentFootprint().GetReference()} pad 1)")
            ok = True
            break
    if not ok:
        # inner (the reviewer's fallback): a via at the pin 43 tip, L3 over L2 to a via beside L11 pad 1
        why = (f"no L1 path from pin 43 to {l_dcc.GetParentFootprint().GetReference()} pad 1 at class clearance + "
               f"0.02 mm, {DC_W[-1]} mm track (between C120 and C117/C116 and their GND vias)")
        v1 = side_via(b, "NRF_DCC", pin_dcc, boxes, toward=_xy(l_dcc), reach=0.6)
        v2 = side_via(b, "NRF_DCC", l_dcc, boxes, toward=_xy(pin_dcc)) if v1 else None
        if v1 and v2 and inner(b, "NRF_DCC", v1, v2, keep, inner_layer):
            report.append(f"NRF_DCC inner (L3): {why}")
        else:
            report.append(f"NRF_DCC NOT routed: {why}; inner: via spots {'found' if v1 and v2 else 'not found'}")
    # 3. NRF_DECD: L3 from the pin 44 tip via to a via beside L11 pad 2; L11 pad 2 -> FB2 on L1
    v1 = tips["NRF_DECD"]
    v2 = side_via(b, "NRF_DECD", l_decd, boxes, toward=_xy(pin_decd)) if v1 else None
    if v1 and v2 and inner(b, "NRF_DECD", v1, v2, keep, inner_layer):
        report.append(f"NRF_DECD: L3 {where(v1)} -> {where(v2)} beside {l_decd.GetParentFootprint().GetReference()} pad 2")
    else:
        report.append(f"NRF_DECD L3 leg not made (pin tip via {bool(v1)}, via beside L11 {bool(v2)})")
    if link(b, "NRF_DECD", l_decd, fb_decd, boxes) is None:
        report.append("NRF_DECD: L11-FB2 straight L1 link not made (left to the generic round)")
    # 4. NRF_DECA: L3 from the pin 46 tip via to a via beside FB2, and to one beside the DECA-DECRF pair (on its side
    #    away from U33: the crystal and RF escapes are between)
    v1 = tips["NRF_DECA"]
    for target, what, kw in ((fb_deca, "FB2", dict(toward=_xy(pin_deca))), (pair[1], "the DECA-DECRF pair (L12/C122)",
                                                                             dict(away=(ux, uy)))):
        v2 = side_via(b, "NRF_DECA", target, boxes, **kw) if v1 else None
        if v1 and v2 and inner(b, "NRF_DECA", v1, v2, keep, inner_layer):
            report.append(f"NRF_DECA: L3 {where(v1)} -> {where(v2)} beside {what}")
        else:
            report.append(f"NRF_DECA to {what} not made (pin tip via {bool(v1)}, its via {bool(v2)})")
    if link(b, "NRF_DECA", pair[0], pair[1], boxes) is None:
        report.append("NRF_DECA: L12-C122 L1 link not made (left to the generic round)")


def main(rounds=3):
    b = load_board(PCB)
    NN.require(b, RF | XTAL | SW | DCDC, "RF/crystal/switch net")      # a listed net missing from the board is a list error
    print(f"escape stubs: {escape_stubs(b)}")
    import fanout_ic
    nw = fanout_ic.widen_stubs(b)
    if nw:
        print(f"fan-out stubs widened to {fanout_ic.STUB_MIN} mm: {nw}")
    import pre_links as PRL
    for ln in PRL.lay(b, PP.keepouts(b)):        # placement.PRE_LINKS (list 9 F); the boxes too (list 11 item 21)
        print("pre-link", ln)
    rep = []
    dcdc(b, PJ.rule_area_boxes(b), rep)
    for r in rep:
        print("dcdc:", r)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)
    prs = []
    for rnd in range(rounds):
        prs = pairs(drc())
        if not prs:
            break
        b = load_board(PCB)
        keep = PJ.rule_area_boxes(b)
        pours = pour_shapes(b)
        PJ.EXTRA = pours
        cores = BD.cores(b) if BD.enabled() else []     # board.NO_UNDER_BODY: no new copper under an IC's body
        ex = exits(b)
        ok, failed = 0, []
        # SCRIPTED_VIA_HOP pairs wait while any other pair is open and a round is left: a hop's via landed in the
        # mouth of the crystal's other line, which then failed its narrower retry (cs_obd OSC1_3 between Y3 pad 4 and
        # U14 pin 7)
        hop_wait = rnd < rounds - 1 and any(n not in VIA_HOP for n, _ in prs)
        # shortest pairs first: a long one routed first walled a short one in (NFC_ANT2_INT round R138's NFC_ANT2 pad)
        for net, (a, c) in sorted(prs, key=lambda pr: abs(pr[1][0][0] - pr[1][1][0]) + abs(pr[1][0][1] - pr[1][1][1])):
            if net in VIA_HOP and hop_wait:
                continue
            w, clr = rule(net)
            # nRF54 0.4 mm pitch pins (FinePitch class: XC/XL crystals, DECRF, DC/DC): the class clearance + 0.02 mm from
            # the first round (a flat 0.2 mm cannot leave a 0.4 mm pitch row) and a 0.025 mm raster
            fine = PP.net_class(net) == "FinePitch"
            if rnd >= 1:                 # fine-pitch pin escapes: narrower track, class clearance + 0.02 mm, finer raster
                w, clr = FALLBACK.get(w, w), 0.15
                fine = True
            elif fine:
                clr = 0.15
            PJ.GRID_MARGIN = 0.5 if rnd >= 2 else 1.0     # last round: half a 0.025 mm cell (the exact check still decides)
            la, lc = side(a[2]), side(c[2])
            if la != lc:
                failed.append(f"{net}: ends on different sides"); continue
            lay = la
            # at least 0.2 mm from RF50 copper, also on the retry (list 5 item 8); the class clearance (power_join
            # clearance(): pair_clearance + 0.02) already asks 0.22
            PJ.NEAR = {n: 0.2 for n in RF if PP.net_class(n) == "RF50"}
            PJ.W, PJ.CLR, PJ.LAYERS, PJ.VIA_COST = w, clr, (lay, lay), 1e9
            PJ.EXTRA = pours + BD.extra(cores, net, (lay,), w / 2 + 0.01)
            PJ.STEP = 0.025 if fine else 0.05
            # start/end at the pins' escape-lane exits, with a lead-in from each pin (pin_exit)
            (a2, lead_a, wa), (c2, lead_c, wc) = pin_exit(ex, net, a), pin_exit(ex, net, c)
            if (a2[0], a2[1]) == (c2[0], c2[1]):
                (a2, lead_a, wa), (c2, lead_c, wc) = (a, None, None), (c, None, None)   # pin and its own stub: as given
            # a SCRIPTED_VIA_HOP pair tries its own side plus the hop layer first: the via costs VIA_COST steps, so the
            # A* stays on one layer only where that is shorter (cs_obd: OSC2_2 and OSC2_3 ran 18-20 mm round their
            # crystals on L6 alone)
            if (net in VIA_HOP and two_layer(b, net, a, c, keep, layers=(lay, b.GetLayerID(VIA_HOP[net])))) or \
                    PJ.join(b, net, a2, c2, keep, lead_a=lead_a, lead_c=lead_c, lead_w=min(x for x in (wa, wc, w) if x)) or \
                    ((lead_a or lead_c) and PJ.join(b, net, a, c, keep)) or \
                    (net in SW and rnd == 0 and pin_row_link(b, net, a, c, ex, keep)) or \
                    (net in SW and rnd == rounds - 1 and two_layer(b, net, a, c, keep)):   # (list 8 item 1: SW_5V)
                ok += 1
                if net in SW:          # list 9 item 8: the widest lead the exact check allows
                    widen_leads(b, net, [pc for pc, _bx, _s, _f in ex.get(net, [])], keep, rule(net)[0])
            else:
                failed.append(f"{net} {a[2][:28]} -> {c[2][:28]}")
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        save_board(PCB, b)
        print(f"scripted round {rnd + 1}: {len(prs)} open RF/crystal/switch pairs, joined {ok}, failed {len(failed)}")
    else:
        prs = pairs(drc())            # what the last round left
    b = load_board(PCB)
    for ln in boost_gnd_vias(b, PJ.rule_area_boxes(b)):     # after SW_5V is routed: the vias keep clear of it
        print("   boost GND via", ln)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)
    # list 10 item 22: only the leads still on the board, one per pin (a lead redone in a later round was listed twice)
    present = {t.m_Uuid.AsString() for t in b.GetTracks()}
    rows = {(v[0], v[1]): v for k, v in LEADS.items() if k in present}
    out = os.path.join(OUT, "scripted_leads.json")               # written every run, empty too (list 11 item 27: an
    os.makedirs(os.path.dirname(out), exist_ok=True)             # earlier run's file was left in place)
    json.dump([dict(net=n, pin=list(pc), lead_before_mm=w0, lead_mm=w1) for n, pc, w0, w1 in rows.values()],
              open(out, "w", encoding="utf-8", newline="\n"), indent=1)
    for n, pc, w0, w1 in rows.values():
        print(f"   lead {n} at {pc}: {w0:.2f} -> {w1:.2f} mm")
    left = prs
    for net, (a, c) in left:
        print("   open:", f"{net} {a[2][:28]} -> {c[2][:28]}")
    if left:                     # list 7 item 10.5: an open scripted net fails gate B
        raise SystemExit(f"route_scripted: {len(left)} scripted RF/crystal/switch-node connection(s) open: "
                         f"{sorted({n for n, _ in left})}")


if __name__ == "__main__":
    main()
