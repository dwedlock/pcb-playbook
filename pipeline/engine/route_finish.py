"""Routing stage (list 14): the signal connections the autorouter left open, by power_join's A* (its grid path
straightened): every two-item unconnected pair of a DRC of the board, plane nets and GND excepted (pours and power
joins carry those), shortest first, at the net's class width (then 0.15, then 0.12 mm on a finer grid), on the outer
layers with a via allowed (the board's signal via), kept off switch-node copper as route_sense does. Rounds repeat
while they join something. What is still open is listed for hand-finishing. Run with KiCad's python (run_route*.sh;
cs_io through run.py)."""
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import netnames as NN                                         # noqa: E402
import bodies as BD                          # noqa: E402
import power_join as PJ                                       # noqa: E402
import power_patch as PP                                      # noqa: E402
import route_sense as RS                                      # noqa: E402
import zone_clear as ZC                                       # noqa: E402
import toolpaths                                              # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PCB = os.environ.get("PCB_FILE", os.path.join(PRJ, f"{BC.NAME}.kicad_pcb"))   # PCB_FILE: a route trial's copy
PP.ESCAPE = False
PP.STRAIGHTEN = PJ.STRAIGHTEN = True
# list 17: each join may start and end on the through vias already joined to its two ends (the fan-out vias gate B
# sank), on any join layer; FINISH_VIA_ENDS=0 turns it off
PJ.VIA_ENDS = os.environ.get("FINISH_VIA_ENDS", "1") == "1"
SKIP = {"GND"}
FAST = {NN.bare(n) for c in ("HighSpeed", "USB90") for n in PP.PL.NETCLASSES.get(c, {}).get("nets", [])}
# placement.FAST_LAYERS: the layers with a solid plane next to them, the only ones fast nets may use (route_fr too)
FAST_LAYERS = {PP.stack()["canon"][n] for n in getattr(PP.PL, "FAST_LAYERS", ())}    # canonical names: F.Cu, In2.Cu

FINISH_PAD = float(os.environ.get("FINISH_PAD", "4"))     # mm: the A* window round each pair (cs_io: 8)
# list 16: FINISH_VIA "d,drill" overrides the A*'s via (the Default class's, 0.35 / 0.2 since the owner's 2026-10-17 rule):
# a trial on a board approved with the older 0.55 / 0.3 class via (cs_core joined 4 more links with 0.45 / 0.2)
FINISH_VIA = os.environ.get("FINISH_VIA", "")


def RAIL(net, _m=[]):
    """A supply rail by check_layer_rules' name test (route_fr puts those on the outer layers only)."""
    if not _m:
        import check_layer_rules as CLR
        _m.append(CLR.supply_matcher(None, use_classes=False))
    return net not in SKIP and _m[0](net)


def zone_keep(zones, net, half):
    """(route_sense.zone_keep is the outline version, for the sense nets.) list 15: other nets' outer-layer power zones (zone_clear.power_zones: gate B's links and pours) as A* obstacles,
    grown by their clearance and half the track or via: a signal through a power link cut its fill (cs_core VSYS).
    list 16: by the frozen gate B copy's fill (holes kept, fractured into one outline each), as zone_clear tests it, not
    by the zone outline: cs_obd's L6 5V pours have 27 and 22 signal pads inside their outlines, walled in by the outline."""
    out = []
    for l, zn, z in zones:
        if zn == NN.bare(net):
            continue
        g = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(l))
        g.Inflate(pcbnew.FromMM(ZC.CLR + half), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.01))
        g.Fracture()
        for i in range(g.OutlineCount()):
            o = g.Outline(i)
            out.append((l, zn, ("poly", [(pcbnew.ToMM(o.CPoint(k).x), pcbnew.ToMM(o.CPoint(k).y)) for k in range(o.PointCount())])))
    return out


def strip_keep(b, half):
    """The strips of the inner power islands (PP.island_strips), grown by the zone clearance and half the via, as via
    obstacles for every other net: a via there cuts the rail's trunk (cs_cam's second route, the 0V9_SG strip)."""
    out = []
    for n, ps in PP.island_strips(b):
        g = pcbnew.SHAPE_POLY_SET(ps)
        g.Inflate(pcbnew.FromMM(ZC.CLR + half), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.01))
        for i in range(g.OutlineCount()):
            o = g.Outline(i)
            out.append((n, ("poly", [(pcbnew.ToMM(o.CPoint(k).x), pcbnew.ToMM(o.CPoint(k).y)) for k in range(o.PointCount())])))
    return out


def join_layers():
    """The A*'s layers: the outer two, or FINISH_LAYERS (canonical names, cs_io 4 layers: F.Cu,In2.Cu,B.Cu)."""
    names = [s for s in os.environ.get("FINISH_LAYERS", "").split(",") if s]
    return tuple(PP.stack()["canon"][n] for n in names) if names else (pcbnew.F_Cu, pcbnew.B_Cu)


def drc():
    rep = os.path.join(tempfile.mkdtemp(prefix="route_finish_"), "drc.json")
    import subprocess
    subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "-o", rep, PCB],
                   capture_output=True, text=True)
    return json.load(open(rep, encoding="utf-8"))


def pairs(j):
    out = []
    plane = set()
    try:
        import route_fr as RF
        plane = {NN.bare(n) for n in RF.PLANE_NETS}
    except Exception:
        pass
    for u in j.get("unconnected_items", []):
        its = u["items"]
        m = re.search(r"\[([^\]]*)\]", its[0]["description"])
        net = NN.bare(m.group(1)) if m else ""
        if net and net not in SKIP and net not in plane and len(its) == 2:
            out.append((net, [(i["pos"]["x"], i["pos"]["y"], i["description"]) for i in its]))
    return out


def escape_pairs():
    """FINISH_REFS (board.ROUTE_ESCAPE_REFS through pcb.py's route_escape step): before Freerouting, only the open pairs
    with an end on a pad of these parts, or on a copper piece that holds one (piece_refs: the DRC may name the track on
    the pad instead). Their nets alone keep their nets in a scratch DRC (power_patch.drc_nets:
    kicad-cli lists at most 499 unconnected items, and before routing the board has more), so every pair is seen.
    cs_probe 184 x 86 route 1: 25 of 49 open signals were at U8 (19 pins with no fan-out spot between pinned decaps),
    U17 and U10 (local links to their resistors and caps that Freerouting walled in)."""
    refs = [r for r in os.environ.get("FINISH_REFS", "").split(",") if r]
    b = load_board(PCB)
    plane = set()
    try:
        import route_fr as RF
        plane = {NN.bare(n) for n in RF.PLANE_NETS}
    except Exception:
        pass
    power = set(PP.POWER)
    nets = {NN.bare(p.GetNetname()) for fp in b.GetFootprints() if fp.GetReference() in refs for p in fp.Pads()}
    nets = {n for n in nets if n and n not in SKIP and n not in plane and n not in power}
    j = PP.drc_nets(PCB, nets, os.path.join(tempfile.mkdtemp(prefix="route_escape_"), "drc.json"))
    tag = tuple(f"of {r} " for r in refs)
    maxlen = float(os.environ.get("FINISH_MAXLEN", "30"))
    b.BuildConnectivity()

    def at_refs(n, e):
        return any(t in e[2] + " " for t in tag) or bool(piece_refs(b, n, e) & set(refs))
    out = [(n, (a, c)) for n, (a, c) in pairs(j) if (at_refs(n, a) or at_refs(n, c))
           and abs(a[0] - c[0]) + abs(a[1] - c[1]) <= maxlen]
    return out


def piece_refs(b, net, end):
    """The parts with a pad on the copper piece that a DRC unconnected end (x, y, description) lies on. The DRC names
    one of the nearest items of the two pieces, and of a pad with a track on it, which one it names is not fixed: on
    cs_probe (2026-11-14) the same open pair came back as 'Pad 1 [/PTI_DP] of U15' from one DRC of the board and as
    the 'Track' of the pre-link on that pad from the next, so escape_pairs, which matched 'of U15' in the description
    alone, dropped pairs at random (4 runs on one board: 2, 2, 2 and 1 of its 2 pairs; 0 in the route_escape step)."""
    x, y, _d = end
    pt = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    tol = pcbnew.FromMM(0.02)
    todo = [t for t in b.GetTracks() if NN.bare(t.GetNetname()) == net and t.HitTest(pt, tol)]
    todo += [p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) == net and p.HitTest(pt, tol)]
    conn = b.GetConnectivity()
    seen, out = set(), set()
    while todo and len(seen) < 5000:
        it = todo.pop()
        k = it.m_Uuid.AsString()
        if k in seen:
            continue
        seen.add(k)
        if it.Type() == pcbnew.PCB_PAD_T:
            out.add(it.GetParentFootprint().GetReference())
        todo += list(conn.GetConnectedTracks(it)) + list(conn.GetConnectedPads(it))
    return out


# mm past a pin's tip where an escape join's A* starts, shortest first: the longer ones clear a fan-out via row
# beside the pins (cs_probe U8: the A* start 0.35 mm out sat between two vias of the 0.8 mm pitch row, inside its margin)
ESC_EXITS = tuple(float(x) for x in os.environ.get("FINISH_EXITS", "0.35,0.75,1.15").split(","))


def pin_lead(b, refs, end, exit_mm=ESC_EXITS[0]):
    """An escape pair's end on a fine-pitch pin of one of `refs` (an SMD pad of a 5+ pad part, longer than wide) ->
    (the point exit_mm past the pin's tip, outward from the part's centre along the pin, the pin centre, the lead
    width: 0.15 mm or 0.8 x the pin's width). Else (end, None, None). The A* cannot start inside a 0.4 / 0.5 mm pitch
    row (its raster margins close every exit: route_scripted.pin_exit, list 7), so the join starts outside it with a
    straight lead-in from the pin (cs_probe 184 x 86: U17 / U10 OVLO, EN and ITIMER pins left open on the bare board)."""
    x, y, d = end
    m = re.search(r"Pad (\S+) \[[^\]]*\] of (\S+) ", d)
    if not m or m.group(2) not in refs:
        return end, None, None
    fp = b.FindFootprintByReference(m.group(2))
    if fp is None or len(fp.Pads()) < 5:
        return end, None, None
    for p in fp.Pads():
        if p.GetNumber() != m.group(1) or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
            continue
        bb = p.GetBoundingBox()
        px, py = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
        if abs(px - x) > 0.05 or abs(py - y) > 0.05:
            continue
        w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
        if max(w, h) < 1.3 * min(w, h) or max(w, h) > 2.0:
            return end, None, None          # a square or large pad (exposed pad, power pin): no lead
        fx, fy = pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)
        if w > h:
            sx = 1 if px > fx else -1
            ex, ey = px + sx * (w / 2 + exit_mm), py
        else:
            sy = 1 if py > fy else -1
            ex, ey = px, py + sy * (h / 2 + exit_mm)
        return (ex, ey, d), (px, py), min(0.15, 0.8 * min(w, h))
    return end, None, None


def via_size():
    if FINISH_VIA:
        d, h = (float(v) for v in FINISH_VIA.split(","))
        return d, h
    pro = json.load(open(os.path.join(PRJ, f"{BC.NAME}.kicad_pro"), encoding="utf-8"))
    d = next((c for c in pro["net_settings"]["classes"] if c["name"] == "Default"), {})
    import vias
    return vias.fit(d.get("via_diameter", 0.35), d.get("via_drill", 0.2))


def setup_pair(b, net, a, c, rnd, zones, strips, cores, vd, vh):
    """power_join's settings for one open pair in finish round rnd (0-3): width, obstacles, layers, via, grid."""
    PJ.W = (max(0.15, PP.class_width(net)), 0.15, 0.12, 0.12)[min(rnd, 3)]
    PJ.CLR = 0.13
    PJ.EXTRA = RS.sw_keep(b) + RS.ve_keep(net) + zone_keep(zones, net, PJ.W / 2)
    PJ.EXTRA_VB = [(n, sh) for _l, n, sh in zone_keep(zones, net, vd / 2)] + strips
    if cores is not None:      # board.NO_UNDER_BODY (bodies.py): no new copper under an IC's body
        PJ.EXTRA += BD.extra(cores, net, (pcbnew.F_Cu, pcbnew.B_Cu), PJ.W / 2 + 0.01)
        PJ.EXTRA_VB += BD.extra_vb(cores, net, vd / 2 + 0.01)
    PJ.LAYERS = join_layers()
    # the layers route_fr gives the net's class (cs_probe route 3: the A* laid PT_DP on L8 and USB lines on
    # L4 / L7, which the impedance check failed, and 1V1 on L4, which the layer rules failed)
    if net in FAST:
        PJ.W = PP.class_width(net)          # an impedance line at its class width or not at all
        PJ.LAYERS = tuple(l for l in PJ.LAYERS if l != pcbnew.B_Cu and (not FAST_LAYERS or l in FAST_LAYERS)) \
            or PJ.LAYERS
    elif RAIL(net):
        PJ.LAYERS = tuple(l for l in PJ.LAYERS if l in (pcbnew.F_Cu, pcbnew.B_Cu)) or PJ.LAYERS
    PJ.VIA_COST = 30
    PJ.VIA_D, PJ.VIA_DRILL = vd, vh
    far = abs(a[0] - c[0]) + abs(a[1] - c[1]) > 8.0
    PJ.STEP = (0.1 if far else 0.05) if rnd < 2 else 0.025   # list 14: a long pair first on a coarser grid
    PJ.GRID_MARGIN = 1.0 if rnd < 3 else 0.5
    PJ.PAD = FINISH_PAD


# A long pair (over 8 mm) the plain A* left with its search limit or blocked, from the second round on, is tried again
# on a corridor (power_join.CORRIDOR): its way found on a 0.1 mm copy of the 0.025 mm masks, then the 0.025 mm search
# kept within 1 mm of it and 2.5 mm of each end (FINISH_CORRIDOR=0 turns it off). The route preview of gate B run 18's
# board: four 24-54 mm joins ran past 3 million nodes on 0.025 mm, and on 0.1 mm could not leave their pins.
CORRIDOR = os.environ.get("FINISH_CORRIDOR", "1") == "1"


def corridor_join(b, net, a, c, keep):
    if not CORRIDOR or abs(a[0] - c[0]) + abs(a[1] - c[1]) <= 8.0 or PJ.FAIL[0] not in ("search limit", "blocked"):
        return False
    st = PJ.STEP
    PJ.STEP, PJ.CORRIDOR = 0.025, (4, 1.0, 2.5)
    try:
        return PJ.join(b, net, a, c, keep)
    finally:
        PJ.STEP, PJ.CORRIDOR = st, None


# The rip-up after the rounds (FINISH_RIPUP=0 turns it off): a pair still open whose end is walled in by the routing
# stage's own copper of other signal nets (Freerouting's, the A*'s, pin_escape's) takes that copper up within
# FINISH_RIPUP_MM of the end (each radius in turn, its pad end first), joins, and the nets taken up join again; kept only
# when all of them are joined, else the board goes back exactly as it was. Never touched: the frozen gate B copy's
# copper, the owner's hand routes, and the nets the finish does not route here (GND and ground nets, plane and power
# nets, supply rails, impedance lines, scripted RF / crystal / switch-node nets, sense nets).
RIPUP = os.environ.get("FINISH_RIPUP", "1") == "1"
RIPUP_R = tuple(float(v) for v in os.environ.get("FINISH_RIPUP_MM", "1.5,2.5").split(",") if v)
# seconds the rip-up may spend in all (each try is up to 4 A* runs): a pair not reached in time stays open and listed
RIPUP_S = float(os.environ.get("FINISH_RIPUP_S", "2700"))


def ckey(t):
    """A via or track by net and geometry (nm), as the routing stage tells the frozen gate B copy's copper apart."""
    n = NN.bare(t.GetNetname())
    if t.GetClass() == "PCB_VIA":
        return ("via", n, t.GetPosition().x, t.GetPosition().y)
    a, c = sorted([(t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)])
    return (t.GetClass(), n, t.GetLayer(), a, c, t.GetWidth())


def hand_keys():
    """hand_routes.json's items (the owner's hand routing), keyed as hand_routes.items() keys them."""
    path = os.path.join(PRJ, "hand_routes.json")
    try:
        data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
    except ValueError:
        data = []
    out = set()
    for d in data:
        if d.get("kind") == "via":
            out.add(("via", NN.bare(d["net"]), round(d["x"], 3), round(d["y"], 3)))
        elif d.get("kind") == "track":
            out.add(("track", NN.bare(d["net"]), d.get("canon"), round(d["x0"], 3), round(d["y0"], 3),
                     round(d["x1"], 3), round(d["y1"], 3)))
    return out


def hkey(t):
    to = lambda v: round(pcbnew.ToMM(v), 3)
    n = NN.bare(t.GetNetname())
    if t.GetClass() == "PCB_VIA":
        return ("via", n, to(t.GetPosition().x), to(t.GetPosition().y))
    a, c = sorted([(to(t.GetStart().x), to(t.GetStart().y)), (to(t.GetEnd().x), to(t.GetEnd().y))])
    return ("track", n, pcbnew.BOARD.GetStandardLayerName(t.GetLayer()), a[0], a[1], c[0], c[1])


def protected_nets():
    """Nets whose copper the rip-up never takes (see RIPUP)."""
    out = set(SKIP) | {NN.bare(g) for g in BC.get("GROUND_NETS", ())} | set(PP.POWER) | set(FAST)
    try:
        import route_fr as RFR
        out |= {NN.bare(n) for n in RFR.PLANE_NETS}
    except Exception:
        pass
    flags = (PP.ESCAPE, PP.STRAIGHTEN, PJ.STRAIGHTEN)     # route_scripted sets these at import: keep the finish's own
    try:
        import route_scripted as RSC
        out |= set(RSC.scripted_nets())
    except Exception:
        pass
    PP.ESCAPE, PP.STRAIGHTEN, PJ.STRAIGHTEN = flags
    try:
        out |= {NN.bare(n) for n in RS.nets()}
    except Exception:
        pass
    return out


def _dist(t, x, y):
    """mm from (x, y) to a via's centre or a track's centre line."""
    if t.GetClass() == "PCB_VIA":
        return math.hypot(pcbnew.ToMM(t.GetPosition().x) - x, pcbnew.ToMM(t.GetPosition().y) - y)
    ax, ay, bx, by = (pcbnew.ToMM(v) for v in (t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y))
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    u = 0 if L == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L))
    return math.hypot(x - ax - u * dx, y - ay - u * dy)


def ripup(left, gate_b, vd, vh):
    """The pairs still open after trying each with the routing copper round its ends taken up (RIPUP)."""
    if gate_b is None:
        print("  rip-up: no frozen gate B copy to tell the routing stage's copper by: skipped")
        return left
    frozen = {ckey(t) for t in gate_b.GetTracks()}
    hand = hand_keys()
    protect = protected_nets()
    tmp = tempfile.mkdtemp(prefix="route_ripup_")
    backup = os.path.join(tmp, "before.kicad_pcb")
    still, any_kept = [], False
    t0 = time.time()

    def try_join(b, net, a, c, keep, zones, strips, cores):
        for rnd in (1, 2):
            setup_pair(b, net, a, c, rnd, zones, strips, cores, vd, vh)
            if PJ.join(b, net, a, c, keep) or corridor_join(b, net, a, c, keep):
                return True
        return False

    def attempt(b, net, a, c, victims, vnets):
        """Take the victims up, join the pair, save, and join every pair the victims' nets were left open by: True when
        the pair and all of those nets are joined (the board on disk is then the new one), else False (the caller puts
        the backup back)."""
        for t in victims:
            g = t.GetParentGroup()
            if g is not None:
                g.RemoveItem(t)
            b.Delete(t)
        keep = PP.keepouts(b)
        zones = ZC.power_zones(gate_b)
        strips = strip_keep(gate_b, vd / 2)
        cores = BD.cores(b) if BD.enabled() else None
        if not try_join(b, net, a, c, keep, zones, strips, cores):
            return False                                  # nothing saved: the board on disk is as it was
        save_board(PCB, b)
        prs = pairs(PP.drc_nets(PCB, set(vnets) | {net}, os.path.join(tmp, "drc.json")))
        if any(n == net for n, _ in prs):
            return False
        if not prs:
            return True
        b = load_board(PCB)
        keep = PP.keepouts(b)
        for n2, (a2, c2) in sorted(prs, key=lambda pr: abs(pr[1][0][0] - pr[1][1][0]) + abs(pr[1][0][1] - pr[1][1][1])):
            if not try_join(b, n2, a2, c2, keep, zones, strips, cores):
                return False
        save_board(PCB, b)
        return not pairs(PP.drc_nets(PCB, set(vnets) | {net}, os.path.join(tmp, "drc.json")))

    for net, (a, c) in left:
        if time.time() - t0 > RIPUP_S:
            still.append((net, (a, c)))
            print(f"  rip-up: {net} not tried (FINISH_RIPUP_S {RIPUP_S:g} s spent)")
            continue
        done = None
        ends = sorted((a, c), key=lambda e: 0 if e[2].startswith("Pad") else 1)     # a pin end first
        for end in ends:
            for r in RIPUP_R:
                b = load_board(PCB)
                victims = [t for t in b.GetTracks() if NN.bare(t.GetNetname()) not in protect
                           and NN.bare(t.GetNetname()) != net and ckey(t) not in frozen and hkey(t) not in hand
                           and _dist(t, end[0], end[1]) < r]
                if not victims:
                    continue
                vnets = sorted({NN.bare(t.GetNetname()) for t in victims})
                shutil.copyfile(PCB, backup)
                try:
                    ok = attempt(b, net, a, c, victims, vnets)
                except Exception as e:                    # whatever went wrong, the board goes back as it was
                    print(f"  rip-up: {net}: {type(e).__name__}: {e}; the board is put back as it was")
                    ok = False
                if not ok:
                    shutil.copyfile(backup, PCB)          # back exactly as it was
                    continue
                done = (end, r, vnets, len(victims))
                any_kept = True
                break
            if done:
                break
        if done:
            end, r, vnets, nv = done
            print(f"  rip-up: {net} joined after {nv} routing item(s) of {', '.join(vnets)} within {r:g} mm of its "
                  f"end {end[2][:40]} were taken up; those nets joined again")
        else:
            still.append((net, (a, c)))
            print(f"  rip-up: {net} still open ({a[2][:36]} -> {c[2][:36]})")
    if any_kept:
        b = load_board(PCB)
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        save_board(PCB, b)
        still = pairs(drc())                      # the board's own count, after the refill
    return still


# A pair still open after the rounds whose end lies on a floating piece, the routing stage's copper of its net that
# holds no pad and touches no zone, has that piece taken out and the rounds run again, so the net's pads are joined
# straight (FINISH_FLOATING=0 turns it off). The DRC's ratsnest runs through such a piece, and its ends may sit where
# no via can go: cs_probe route 8 (2026-11-14), zone_clear took the two vias of Freerouting's PT_DVDT run on L7 out of
# PT_VEF's approved L1 pour, and every A* round and the rip-up tried to reach the L7 piece there, 0.4 and 0.8 mm away.
# The dead-end sweep (dangling.py) takes such a piece out anyway.
FLOATING = os.environ.get("FINISH_FLOATING", "1") == "1"
COPPER = (pcbnew.PCB_TRACE_T, pcbnew.PCB_VIA_T, pcbnew.PCB_ARC_T)


def floating(b, net, end, frozen, hand):
    """The uuids of the copper piece an open pair's end (x, y, DRC description) names when the piece is floating: no
    pad, no zone, and none of it the frozen gate B copy's or the owner's hand routes. Else an empty set. Only the
    named item counts: an L3 track of one piece and an L7 track of another may end on the same point (b's connectivity
    must be built)."""
    x, y, d = end
    m = re.match(r"(Track|Arc|Via) \[[^\]]*\] on ([^,]+)", d)
    if not m:
        return set()                         # a pad or a zone
    pt = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    tol = pcbnew.FromMM(0.02)
    via = m.group(1) == "Via"
    hit = [t for t in b.GetTracks() if NN.bare(t.GetNetname()) == net and t.HitTest(pt, tol)
           and (t.Type() == pcbnew.PCB_VIA_T) == via and (via or b.GetLayerName(t.GetLayer()) == m.group(2).strip())]
    if not hit:
        return set()
    conn = b.GetConnectivity()
    out = set()
    for h in hit:
        for it in [h] + list(conn.GetConnectedItems(h)):
            if it.Type() not in COPPER:
                return set()
            t = it.Cast()
            if ckey(t) in frozen or hkey(t) in hand:
                return set()
            out.add(t.m_Uuid.AsString())
    return out


def drop_floating(left, gate_b):
    """FLOATING: the floating pieces the open pairs in `left` end on, taken out of the board on disk (the zones filled
    again). Returns how many items went."""
    if gate_b is None:
        return 0
    frozen = {ckey(t) for t in gate_b.GetTracks()}
    hand = hand_keys()
    b = load_board(PCB)
    b.BuildConnectivity()
    gone = set()
    for net, ends in left:
        for e in ends:
            gone |= floating(b, net, e, frozen, hand)
    if not gone:
        return 0
    nets = {}
    for t in [t for t in b.GetTracks() if t.m_Uuid.AsString() in gone]:
        n = NN.bare(t.GetNetname())
        nets[n] = nets.get(n, 0) + 1
        g = t.GetParentGroup()
        if g is not None:
            g.RemoveItem(t)
        b.Delete(t)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)
    print("  floating: took out " + ", ".join(f"{c} item(s) of {n}" for n, c in sorted(nets.items()))
          + " (pieces with no pad that open pairs ended on); the rounds again")
    return len(gone)


def set_dirs():
    """list 16: on the inner signal layers the A* keeps each layer's direction (placement.ROUTE_LAYER_COSTS, as
    power_join's JOIN_DIR): FINISH_LAYERS with L3/L4 otherwise lays diagonal and wrong-way copper there (the direction
    rule is for inner layers; the outer two stay free). FINISH_DIR=0 turns it off. gnd_ripup's joins use it too."""
    if os.environ.get("FINISH_DIR", "1") == "1":
        PJ.DIRF.clear()
        PJ.DIRF.update({l: f for l, f in PJ.dir_factors().items() if l not in (pcbnew.F_Cu, pcbnew.B_Cu)})
        # list 17: an inner layer ROUTE_LAYER_COSTS leaves out keeps the stack rule's direction, at local_links' factors
        # (cs_probe lists only its outer layers there, so the A* laid diagonal runs on L3 and L4, whose wrong-way copper
        # was at 16 and 15 % of the 15 % rule before the finish)
        for name, d in PP.stack().get("direction", {}).items():
            lid = PP.stack()["canon"].get(name)
            if lid is not None and lid not in PJ.DIRF and lid not in (pcbnew.F_Cu, pcbnew.B_Cu):
                PJ.DIRF[lid] = {"h": 1.0, "v": 5.0, "d": 3.0} if d == "horizontal" else {"h": 5.0, "v": 1.0, "d": 3.0}


def main(max_rounds=4):
    vd, vh = via_size()
    set_dirs()
    gb = os.path.join(PRJ, "gateB", f"{BC.NAME}_power.kicad_pcb")
    gate_b = load_board(gb) if os.path.exists(gb) else None          # its fills: zone_keep (else the routed board's)
    left = rounds(max_rounds, vd, vh, gate_b)
    if left and FLOATING and not os.environ.get("FINISH_REFS") and drop_floating(left, gate_b):
        left = rounds(max_rounds, vd, vh, gate_b)
    if left and RIPUP and not os.environ.get("FINISH_REFS"):
        left = ripup(left, gate_b, vd, vh)
    b = load_board(PCB)
    for t in b.GetTracks():
        t.SetLocked(True)
    save_board(PCB, b)
    for net, (a, c) in left:
        print("   open:", f"{net} {a[2][:40]} -> {c[2][:40]}")
    print(f"route finish: {len(left)} signal pair(s) left open")


def rounds(max_rounds, vd, vh, gate_b):
    """The A* rounds over the open pairs: the pairs still open after them."""
    left = []
    for rnd in range(max_rounds):
        prs = escape_pairs() if os.environ.get("FINISH_REFS") else pairs(drc())
        left = prs
        if not prs:
            break
        b = load_board(PCB)
        had = {t.m_Uuid.AsString() for t in b.GetTracks()}
        keep = PP.keepouts(b)          # list 15: the placement keep-out boxes too, not only rule areas
        zones = ZC.power_zones(gate_b or b)
        strips = strip_keep(gate_b or b, vd / 2)
        cores = BD.cores(b) if BD.enabled() else None
        ok = 0
        for net, (a, c) in sorted(prs, key=lambda pr: abs(pr[1][0][0] - pr[1][1][0]) + abs(pr[1][0][1] - pr[1][1][1])):
            setup_pair(b, net, a, c, rnd, zones, strips, cores, vd, vh)
            refs = [r for r in os.environ.get("FINISH_REFS", "").split(",") if r]
            done = False
            for ex in ESC_EXITS:
                (a2, la, wa), (c2, lc, wc) = pin_lead(b, refs, a, ex), pin_lead(b, refs, c, ex)
                if not (la or lc):
                    break
                if PJ.join(b, net, a2, c2, keep, lead_a=la, lead_c=lc, lead_w=min(x for x in (wa, wc, PJ.W) if x)):
                    done = True
                    break
            if done or PJ.join(b, net, a, c, keep) or (rnd >= 1 and corridor_join(b, net, a, c, keep)):
                ok += 1
        # the A* may run along its own net's copper from where it starts or before it stops: those segments go
        gone = PJ.prune(b, [t for t in b.GetTracks() if t.m_Uuid.AsString() not in had]) if ok else 0
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        save_board(PCB, b)
        print(f"finish round {rnd + 1}: {len(prs)} open signal pairs, joined {ok}"
              + (f", {gone} segment(s) that only doubled their net's copper taken out" if gone else ""))
        if not ok and rnd >= 2:          # list 14: the finer rounds (0.12 mm, 0.025 mm grid) still get their turn
            break
    else:
        left = escape_pairs() if os.environ.get("FINISH_REFS") else pairs(drc())
    return left


if __name__ == "__main__":
    main(int(os.environ.get("FINISH_ROUNDS", "4")))       # FINISH_ROUNDS=0: straight to the rip-up (a trial)
