"""Outer-layer GND pours + stitching (routing stage, after the signal and plane-net passes): a GND zone over the whole
L1 and L6 (lowest priority, outside the antenna keep-outs), filled round everything already routed, so most GND pads join
GND through surface copper instead of each needing its own via; then stitching vias wherever a via fits inside a filled
GND area (clear of every other net on every layer it passes), tying each pour island to the L2 plane. Islands that end
up with no via are dropped by the fill. Run with KiCad's python on the routed board."""
import json
import math
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board
import power_stage as PS
import power_patch as PP
import ve_region_check as VR                 # noqa: E402  cs_io VE side keep-out (list 10 item 10)
import netnames as NN


def _pour_min_w():
    """The pours' minimum width: 0.2 mm, or 0.05 mm over the board's min_connection where that is 0.2 or more (a 2 oz
    board's 0.2 mm floor: KiCad's fill left 0.175-0.18 mm necks under a 0.2 mm minimum, cs_satpower gate B run 3)."""
    try:
        import necks
        mc = necks.min_connection(PP.PCB)
    except Exception:
        mc = 0.0
    return 0.2 if mc < 0.2 - 1e-9 else round(mc + 0.05, 3)


POUR_MIN_W = _pour_min_w()

TO, MM = pcbnew.ToMM, pcbnew.FromMM
import vias                                 # noqa: E402  fit(): no via under the board's VIA_MIN_HOLE
VIA_D, VIA_DRILL = vias.fit(0.45, 0.2)
PITCH = float(os.environ.get("STITCH_PITCH", "1.2"))   # mm: stitching grid (cs_io 4-layer gate B: sparse, 4.0)
CLR = 0.15 + PP.MARGIN   # mm: via edge to other-net copper on the inner signal layers (GND's class 0.15 + margin)
EDGE = 0.5            # mm: via disc inside the filled pour by this much
PAD_GAP = 0.05        # mm: via copper to any pad (list 9 item 10; the escape check's own-pad gap)
TIE_SIZES = ((VIA_D, VIA_DRILL), vias.fit(0.35, 0.2))   # mm: a join via, the stitching via first, then the signal via (gnd_reach)
TIE_TRIES = 2000      # join_orphans: spots tried per piece, nearest its pads first
ISLAND_TIES = []      # join vias laid through another net's inner island this run (save_ties; island_vias keeps them)


VE_SIDE = getattr(PS.PL, "VE_SIDE", None)        # cs_io: the VE.Direct side (list 9 F, the review session's call 2)


def ve_regions(side):
    """(VE side, barrier strip) of one board side as KiCad poly sets, or (None, None) on a board without one."""
    if not VE_SIDE:
        return None, None
    x0, x1, y0, y1 = PS.PL.BARRIER_STRIP[side]
    return PS.ps_poly(VE_SIDE[side]), PS.rect_ps(x0, y0, x1, y1)


def pour_layers(filtered=True):
    """(layer, VE_SIDE key, name) of each GND pour: L1, the board's GND plane layers that are not cs_core's power-stage
    planes (cs_io's 4-layer L2, list 14; cs_core builds its L2 in power_stage), and the bottom layer."""
    names = PS.ST["names"]
    inner = [(l, b_key(l), names[l].split("_")[0]) for l in PS.ST.get("gnd_planes", ()) if PS.ST.get("power") is None]
    out = [(pcbnew.F_Cu, "F", "L1"), *inner, (pcbnew.B_Cu, "B", f"L{len(names)}")]
    only = [s for s in os.environ.get("POUR_LAYERS", "").split(",") if s] if filtered else []   # "In1": plane only
    return [o for o in out if not only or o[1] in only]


def b_key(layer):
    return {pcbnew.In1_Cu: "In1", pcbnew.In2_Cu: "In2"}.get(layer, "B")


def cu_layers():
    """Copper layers a GND group is traced on: the outer layers and any GND plane gnd_pour pours (cs_io L2)."""
    return tuple(l for l, _s, _n in pour_layers(filtered=False))


def box_cut(b, layer):
    """POUR_CUT_BOXES=1 (the routed gate B's pour): the placement keep-out boxes that keep tracks off `layer` and do
    not allow GND (no GND pad of an allowed part inside), as keepout_check.py reads them. Those are signal lanes (cs_cam's
    SG2002 camera, SDIO and microSD lanes): a GND fill there failed gate B's keep-out check 16 times, and the pour is
    not redrawn after routing (a pour already on the board is kept), so the lanes stay free of L1 GND fill."""
    pad_net = {(p.GetParentFootprint().GetReference(), p.GetNumber()): NN.bare(p.GetNetname())
               for fp in b.GetFootprints() for p in fp.Pads()}
    out = pcbnew.SHAPE_POLY_SET()
    for x0, y0, x1, y1, lays, no_tr, _no_via, allow, kind in PP.keepouts(b):
        if kind != "box" or not no_tr or layer not in lays or "GND" in {pad_net.get(a) for a in allow}:
            continue
        r = pcbnew.SHAPE_POLY_SET()
        r.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            r.Append(MM(x), MM(y))
        out.BooleanAdd(r)
    return out


def corner_holes(b, layer):
    """A big GND through-hole pad (a mounting hole) within 1 mm of the board edge: its box grown by 1 mm and run out to
    that edge. The pour between its ring and the edge is a crescent joined by necks thinner than the board's connection
    width (cs_probe 2026-10-19: H4's 6.4 mm pad 0.3 mm from the top-right corner left a 0.11 mm neck), and a round cut
    leaves a wedge where it meets the pour's edge, so the cut is square. The pad still reaches GND through its barrel,
    so the cut is on the outer layers only: an inner GND plane gnd_pour pours keeps the hole (cs_rad 2026-10-26, 4-layer:
    the cut on L2 as well left all six holes with no copper on any layer; cs_ptz's L2 met its holes 0.35 mm from the
    edge with no neck)."""
    out = pcbnew.SHAPE_POLY_SET()
    if layer not in (pcbnew.F_Cu, pcbnew.B_Cu):
        return out
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_PTH or NN.bare(p.GetNetname()) != "GND" or not p.IsOnLayer(layer):
                continue
            bb = p.GetBoundingBox()
            x0, y0, x1, y1 = (pcbnew.ToMM(v) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()))
            if min(x1 - x0, y1 - y0) < 3.0:
                continue
            ex0, ey0, ex1, ey1 = PS.BX0, PS.BY0, PS.BX0 + PS.W, PS.BY0 + PS.H
            if min(x0 - ex0, y0 - ey0, ex1 - x1, ey1 - y1) >= 1.0:
                continue
            c = [x0 - 1.0, y0 - 1.0, x1 + 1.0, y1 + 1.0]
            for i, (gap, edge) in enumerate(((x0 - ex0, ex0), (y0 - ey0, ey0), (ex1 - x1, ex1), (ey1 - y1, ey1))):
                if gap < 1.0:
                    c[i] = edge - 1.0 if i < 2 else edge + 1.0
            r = pcbnew.SHAPE_POLY_SET(); r.NewOutline()              # page mm (PS.rect_ps takes the board frame)
            for x, y in ((c[0], c[1]), (c[2], c[1]), (c[2], c[3]), (c[0], c[3])):
                r.Append(MM(x), MM(y))
            out.BooleanAdd(r)
    return out


def add_pours(b):
    """{net: [zones]}: host GND over each outer layer (outside the VE side by placement.MOAT and outside the barrier
    strip, where a board has one) and VE_GND over the VE side."""
    made = {}
    for layer, side, name in pour_layers():
        ve, strip = ve_regions(side)
        cut = PS.keepout_ps(b, layer)       # rule areas on this layer read from the board (cs_io's U6 isolation gap)
        # placement keep-out boxes on this layer ('F' boxes on L1, 'both' boxes on every layer): keepout_check fails a pour
        # in one (cs_probe 2026-10-17: the L1 GND pour in the screen ribbon's box in front of the FH12)
        for x0, y0, x1, y1, bside, *_ in getattr(PS.PL, "KEEPOUT_BOXES", []):
            if bside == "both" or (bside == "F" and layer == pcbnew.F_Cu):
                cut.BooleanAdd(PS.rect_ps(x0, y0, x1, y1))
        # placement.POUR_CUTS (x0, y0, x1, y1, side, why), board frame: strips where the outer GND pour would only be a
        # band thinner than its 0.2 mm minimum between two rows of other-net pads; the fill leaves rounded blobs that
        # touch at points, each a connection_width warning that kicad-cli places at the zone's anchor, not at the neck
        # (cs_probe 2026-10-30: six between U2's top pin row and R6-R8)
        for x0, y0, x1, y1, bside, *_ in getattr(PS.PL, "POUR_CUTS", []):
            if bside == "both" or (bside == "F" and layer == pcbnew.F_Cu) or (bside == "B" and layer == pcbnew.B_Cu):
                cut.BooleanAdd(PS.rect_ps(x0, y0, x1, y1))
        # 0.4 mm in, past the 0.3 mm edge rule: at 0.3 the corner arcs' chord points touch the edge clearance and the
        # fill kept a 0.11 mm neck there (cs_probe 2026-10-19, gate B connection_width at the top-right corner)
        host = PS.board_ps(0.4)
        if cut.OutlineCount():
            host.BooleanSubtract(cut)
        if os.environ.get("POUR_CUT_BOXES") == "1":
            host.BooleanSubtract(box_cut(b, layer))
        host.BooleanSubtract(corner_holes(b, layer))
        # list 11 item 14: dead pads that still carry another board's rails through the cable (cs_io J1.11-13: the
        # core's VSYS and 5V_SW) keep the pour placement.DEAD_PAD_CLEAR mm away (the class clearance left 0.2 mm)
        dead, dclr = getattr(PS.PL, "DEAD_PADS", ()), getattr(PS.PL, "DEAD_PAD_CLEAR", 0.5)
        if dead:
            from design import ROLE
            fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
            for role, num in dead:
                p = next(q for q in fps[ROLE[role]].Pads() if q.GetNumber() == num)
                ring = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(ring, layer, MM(dclr), MM(0.005), pcbnew.ERROR_OUTSIDE)
                host.BooleanSubtract(ring)
        parts = [("GND", host)]
        if ve is not None:
            moat = pcbnew.SHAPE_POLY_SET(ve)
            moat.Inflate(MM(PS.PL.MOAT), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, MM(0.005))
            host.BooleanSubtract(moat)
            host.BooleanSubtract(strip)
            vez = pcbnew.SHAPE_POLY_SET(ve)
            vez.BooleanIntersection(PS.board_ps(0.3))
            if cut.OutlineCount():
                vez.BooleanSubtract(cut)
            vez.BooleanSubtract(strip)
            parts.append(("VE_GND", vez))
        have = {z.GetZoneName() for z in b.Zones()}
        for net, ps in parts:
            if f"{name}_{net}_pour" in have:            # poured already (cs_io 4 layers: L2 at gate B, L1/L4 after routing)
                continue
            ps.Simplify()
            for k in range(ps.OutlineCount()):
                one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(ps.Outline(k))
                for h in range(ps.HoleCount(k)):        # list 12 item 15: the holes too (the dead pads' rings were
                    one.AddHole(ps.Hole(k, h))          # dropped with them, leaving the class clearance's 0.2 mm)
                z = PS.add_zone(b, layer, net, one, 0, f"{name}_{net}_pour", clearance=0.2, full=True)   # solid
                z.SetMinThickness(MM(POUR_MIN_W))
                # list 11 item 15: through-hole pads on spokes (barrel fill), SMD pads solid; the spokes' width from
                # placement.POUR_THT_SPOKES (width, gap), e.g. 4 x 0.5 mm carry well over the 0.9 A a cs_io GND pin sees
                spokes = getattr(PS.PL, "POUR_THT_SPOKES", None)
                if spokes:
                    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
                    z.SetThermalReliefSpokeWidth(MM(spokes[0])); z.SetThermalReliefGap(MM(spokes[1]))
                z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)   # islands kept until the stitch vias are in
                made.setdefault(net, []).append(z)
    return made


def other_copper(b, net="GND"):
    """(x, y, r, clearance) discs and (seg, half width, clearance) of other nets' copper on the inner signal layers + every
    other net's via, for via clearance. The clearance is the pair's DRC clearance + margin, at least CLR: cs_obd's GND is
    in its Power class (0.2 mm), and stitching vias at CLR's 0.17 mm from inner tracks were 3 DRC errors."""
    segs, discs = [], []
    for t in b.GetTracks():
        if NN.bare(t.GetNetname()) == net:
            continue
        c = max(CLR, PP.pair_clearance(net, t.GetNetname()) + PP.MARGIN)     # DRC's pair clearance (cs_obd: GND in Power, 0.2)
        if t.GetClass() == "PCB_VIA":
            discs.append((TO(t.GetPosition().x), TO(t.GetPosition().y), TO(t.GetWidth(pcbnew.F_Cu)) / 2, c))
        elif t.GetLayer() in PS.ST["inner_signal"]:
            segs.append((TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2, c))
    holes = []          # every drilled hole (any net, GND included): hole-to-hole spacing for the stitching vias
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                if NN.bare(p.GetNetname()) != "GND":
                    discs.append((TO(p.GetPosition().x), TO(p.GetPosition().y), TO(max(p.GetSize().x, p.GetSize().y)) / 2,
                                  max(CLR, PP.pair_clearance(net, p.GetNetname()) + PP.MARGIN)))
                holes.append((TO(p.GetPosition().x), TO(p.GetPosition().y), TO(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2))
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            holes.append((TO(t.GetPosition().x), TO(t.GetPosition().y), TO(t.GetDrillValue()) / 2))
    other_copper.holes = holes
    return segs, discs


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def islands(b, net_name="GND"):
    """list 15: the outlines of other nets' zones on the inner layers (cs_core's L5 rail islands), the L5 background
    (power_stage.BACKGROUND) excepted. A stitching via never goes through one: each cut a clearance hole in the island's
    fill, and after routing's 2051 stitching vias VSYS's drop to R38 went from 25.1 to 52.4 mV (limit 50)."""
    out = pcbnew.SHAPE_POLY_SET()
    outer = (pcbnew.F_Cu, pcbnew.B_Cu)
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) in (net_name, getattr(PS, "BACKGROUND", None)):
            continue
        if any(l not in outer for l in z.GetLayerSet().CuStack()):
            out.BooleanAdd(pcbnew.SHAPE_POLY_SET(z.Outline()))
    return out


def stitch(b, pours, net_name="GND"):
    segs, discs = other_copper(b, net_name)
    gnd_vias = [(TO(t.GetPosition().x), TO(t.GetPosition().y)) for t in b.GetTracks()
                if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == net_name]
    # a via must sit inside the filled GND on BOTH outer layers' pours where it lands? No: one layer is enough to tie that
    # island; it must only be clear of other nets everywhere (outer layers: guaranteed by sitting inside the fill there or
    # by the other side's fill having a clearance hole for it after refill).
    fills = {z.GetLayer(): z.GetFilledPolysList(z.GetLayer()) for z in pours}
    keep = PS.keepout_ps(b)             # every rule area on any layer (a through via crosses them all)
    gap = PP.hole_gap()                 # drill edge to drill edge: the board's hole-to-hole rule + margin (was 0.3)
    net = NN.find(b, net_name)
    made = 0
    bb = b.GetBoardEdgesBoundingBox()
    x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
    r = VIA_D / 2
    # list 9 item 10: a stitching via never sits in a pad (any net, its own GND pads included: no via in pad), with the
    # escape check's 0.05 mm kept. The GND fill covers GND pads, so "inside the fill" alone allowed it.
    pads = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            bx_ = p.GetBoundingBox()
            pads.append((TO(bx_.GetLeft()), TO(bx_.GetTop()), TO(bx_.GetRight()), TO(bx_.GetBottom()), p))

    def in_pad(x, y):
        m = r + PAD_GAP
        dot = pcbnew.SHAPE_SEGMENT(pcbnew.VECTOR2I(MM(x), MM(y)), pcbnew.VECTOR2I(MM(x), MM(y)), MM(VIA_D))
        for px0, py0, px1, py1, p in pads:
            if px0 - m <= x <= px1 + m and py0 - m <= y <= py1 + m:
                if any(p.IsOnLayer(l) and p.GetEffectiveShape(l).Collide(dot, MM(PAD_GAP)) for l in (pcbnew.F_Cu, pcbnew.B_Cu)):
                    return True
        return False
    isl = islands(b, net_name)
    y = y0 + PITCH / 2
    while y < y1:
        x = x0 + PITCH / 2
        while x < x1:
            if isl.OutlineCount() and isl.Collide(pcbnew.VECTOR2I(MM(x), MM(y)), MM(r + CLR)):
                x += PITCH
                continue
            ok_layers = 0
            for lay, f in fills.items():
                pts = [(x, y)] + [(x + (r + EDGE) * math.cos(a * math.pi / 4), y + (r + EDGE) * math.sin(a * math.pi / 4))
                                  for a in range(8)]
                if all(f.Contains(pcbnew.VECTOR2I(MM(px), MM(py))) for px, py in pts):
                    ok_layers += 1
            # the via passes both outer layers: it must be inside the GND fill on both (no other-net copper there)
            if ok_layers == len(fills) \
                    and not (keep.OutlineCount() and keep.Collide(pcbnew.VECTOR2I(MM(x), MM(y)), MM(r))) \
                    and all(math.hypot(x - dx, y - dy) >= r + dr + c for dx, dy, dr, c in discs) \
                    and all(seg_dist(x, y, *s[:4]) >= r + s[4] + s[5] for s in segs) \
                    and all(math.hypot(x - gx, y - gy) >= PITCH * 0.6 for gx, gy in gnd_vias) \
                    and all(math.hypot(x - hx, y - hy) >= VIA_DRILL / 2 + hr + gap for hx, hy, hr in other_copper.holes) \
                    and not in_pad(x, y) and not VR.seg_blocked(net_name, x, y, x, y, r):    # list 10 item 10
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
                v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(net)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                b.Add(v); made += 1
                gnd_vias.append((x, y))
                other_copper.holes.append((x, y, VIA_DRILL / 2))
            x += PITCH
        y += PITCH
    return made


def groups(b, net):
    """Connected groups of a net's outer-layer copper (and its GND plane's, cs_io L2): fill pieces, pads, vias and
    tracks (shapes touching)."""
    outer = cu_layers()
    items = []                                   # (kind, layers, shape per layer)
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != net:
            continue
        for l in outer:
            if not z.IsOnLayer(l):
                continue
            fl = z.GetFilledPolysList(l)
            for i in range(fl.OutlineCount()):
                one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(fl.Outline(i))
                for h in range(fl.HoleCount(i)):
                    one.AddHole(fl.Hole(i, h))
                items.append(("fill", {l: one}, one.BBox()))
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) == net:
                items.append(("pad", {l: p.GetEffectiveShape(l) for l in outer if p.IsOnLayer(l)}, p.GetBoundingBox()))
    for t in b.GetTracks():
        if NN.bare(t.GetNetname()) != net:
            continue
        if t.GetClass() == "PCB_VIA":
            sh = pcbnew.SHAPE_SEGMENT(t.GetPosition(), t.GetPosition(), t.GetWidth(pcbnew.F_Cu))
            items.append(("via", {l: sh for l in outer}, t.GetBoundingBox()))
        elif t.GetLayer() in outer:
            items.append(("track", {t.GetLayer(): t.GetEffectiveShape(t.GetLayer())}, t.GetBoundingBox()))
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i, (ki, li, bi) in enumerate(items):
        for j in range(i + 1, len(items)):
            kj, lj, bj = items[j]
            if not bi.Intersects(bj):
                continue
            for l in set(li) & set(lj):
                a, c = li[l], lj[l]
                if ki == "fill" and kj == "fill":
                    continue                     # two fill pieces of one layer never touch (they would be one piece)
                hit = a.Collide(c, 0) if ki == "fill" else c.Collide(a, 0) if kj == "fill" else a.Collide(c, 0)
                if hit:
                    parent[find(i)] = find(j)
                    break
    out = {}
    for i in range(len(items)):
        out.setdefault(find(i), []).append(items[i])
    return sorted(out.values(), key=len, reverse=True)


def inner_fills(b, net):
    """The net's fill pieces on the copper layers groups() does not trace (power_stage's solid L2 GND plane on cs_core
    and cs_probe), one SHAPE_POLY_SET per piece."""
    traced = set(cu_layers())
    out = []
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != net:
            continue
        for l in z.GetLayerSet().CuStack():
            if l in traced:
                continue
            fl = z.GetFilledPolysList(l)
            for i in range(fl.OutlineCount()):
                one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(fl.Outline(i))
                for h in range(fl.HoleCount(i)):
                    one.AddHole(fl.Hole(i, h))
                out.append(one)
    return out


def plane_tied(g, main, fills):
    """True when one of a group's vias or through-hole pads reaches an inner fill piece that the main group reaches
    too: the piece is tied already, as KiCad's DRC sees it, though groups() (outer copper only) shows it apart. cs_probe's
    routed board (2026-11-06): 15 pieces looked apart where the DRC showed 11, and after the stitching grid 5 where it
    showed 2; cs_core (list 35) spent two hours on such pieces before its own DRC check."""
    def through(items):
        for kind, lays, bb in items:
            if kind == "via" or (kind == "pad" and len(lays) > 1):
                yield next(iter(lays.values())), bb
    for i, f in enumerate(fills):
        fb = f.BBox()
        if any(fb.Intersects(bb) and f.Collide(sh, 0) for sh, bb in through(g)) and \
                any(fb.Intersects(bb) and f.Collide(sh, 0) for sh, bb in through(main)):
            return True
    return False


def reached_fills(main, fills):
    """The inner fill pieces (inner_fills) that one of the main group's vias or through-hole pads touches."""
    th = [(sh, bb) for kind, lays, bb in main if kind == "via" or (kind == "pad" and len(lays) > 1)
          for sh in (next(iter(lays.values())),)]
    return [f for f in fills if any(f.BBox().Intersects(bb) and f.Collide(sh, 0) for sh, bb in th)]


def clip_box(ps, x0, y0, x1, y1):
    """ps cut to a box (mm): point tests on a board-wide fill (the L2 plane, with thousands of holes) are slow."""
    rect = pcbnew.SHAPE_POLY_SET()
    rect.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        rect.Append(MM(x), MM(y))
    out = pcbnew.SHAPE_POLY_SET(ps)
    out.BooleanIntersection(rect)
    return out


def outer_fills(b, net):
    """{outer layer: other nets' filled copper there} (a through via in one would cut a hole in that pour)."""
    out = {l: pcbnew.SHAPE_POLY_SET() for l in cu_layers()}
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) == net:
            continue
        for l in out:
            if z.IsOnLayer(l):
                out[l].BooleanAdd(z.GetFilledPolysList(l))
    return out


def join_orphans(b, net):
    """List 9 F (cs_io): pieces of a pour the stitching grid left apart from the net's largest group (the GND round the
    USB-C connectors' GND pins, C1, C9, U6 pin 4), each joined by one via (via_tie), else a short track to the main
    group (track_to_main). A piece whose own via already reaches an inner fill of the net that the main group reaches
    (plane_tied) is left as it is. Returns (joined, still apart)."""
    gs = groups(b, net)
    if len(gs) < 2:
        return 0, 0
    main = gs[0]
    fills = inner_fills(b, net)
    tied = [g for g in gs[1:] if fills and plane_tied(g, main, fills)]
    if tied:
        print(f"gnd_pour: {len(tied)} {net} piece(s) tied to an inner fill through their own vias (not joined again)")
        gs = [main] + [g for g in gs[1:] if not any(g is t for t in tied)]
    mfill = {l: pcbnew.SHAPE_POLY_SET() for l in cu_layers()}
    for kind, lays, bb in main:
        if kind == "fill":
            for l, ps in lays.items():
                mfill[l].BooleanAdd(ps)
    reach = reached_fills(main, fills)
    isl = []                              # (net, outline) of other nets' inner-layer zones, as islands() takes them
    for z in b.Zones():
        n = NN.bare(z.GetNetname())
        if not z.GetIsRuleArea() and n not in (net, getattr(PS, "BACKGROUND", None)) and \
                any(l not in (pcbnew.F_Cu, pcbnew.B_Cu) for l in z.GetLayerSet().CuStack()):
            isl.append((n, pcbnew.SHAPE_POLY_SET(z.Outline())))
    oth = outer_fills(b, net)
    names = pad_index(b, net)
    joined = apart = 0
    for g in gs[1:]:
        done = via_tie(b, net, g, mfill, reach, isl, oth, names)
        if not done:                       # no via spot: a short track on the piece's layer to the main group's nearest via
            done = track_to_main(b, net, g, main)
        joined += done
        apart += not done
    return joined, apart


def via_tie(b, net, g, mfill, reach, isl, oth, names):
    """One via joining piece g to the main group. A spot holds the via's whole disc inside the piece's fill (the fills
    already keep their clearances, so no edge margin) and inside the main group's fill on the other outer layer or an
    inner fill of the net the main group reaches (the L2 plane: cs_probe's 8 layers, 2026-11-06, where the other outer
    layer is often parts and signals), and is clear of other nets' fills on the other outer layer; checked exactly
    (power_patch.exact_violations). Spots clear of other nets' inner islands come first, nearest the piece's pads, the
    stitching via before the signal via: island_vias removes routing-stage GND vias through an island (cs_probe route 22:
    five joins in the L5 VIO and PU_RAIL islands removed, six GND pieces left apart). A piece over an island with no spot
    clear of it takes its via through it, as gate B's gnd_reach does, where gate B's neck rule still passes
    (local_links.via_necks), listed in ISLAND_TIES (save_ties: island_vias keeps it)."""
    pads = [bb for kind, lays, bb in g if kind == "pad"]
    if pads:
        cx = sum(TO(q.GetCenter().x) for q in pads) / len(pads)
        cy = sum(TO(q.GetCenter().y) for q in pads) / len(pads)
    cands = []
    for kind, lays, bb in g:
        if kind != "fill":
            continue
        (l, ps), = lays.items()
        others = [o for o in cu_layers() if o != l]
        x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
        if not pads:
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        for si, (vd, vdrill) in enumerate(TIE_SIZES):
            r = vd / 2
            for x, y, over in spot_grid(ps, x0, y0, x1, y1, r, others, mfill, reach, isl, oth):
                cands.append((bool(over), si, math.hypot(x - cx, y - cy), x, y, vd, vdrill, over))
    cands.sort(key=lambda c: c[:3])
    ni = NN.find(b, net)
    tries = 0
    for over, _si, _d, x, y, vd, vdrill, isl_nets in cands:
        if tries >= TIE_TRIES:
            break
        tries += 1
        if over:
            import local_links as LL
            if LL.via_necks(b, net, [(x, y, vd / 2)], [(t["at"][0], t["at"][1], t["d"] / 2) for t in ISLAND_TIES],
                            items_only=True):
                continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetWidth(MM(vd)); v.SetDrill(MM(vdrill)); v.SetNet(ni)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        b.Add(v)
        if PP.exact_violations(b, [v], net):
            b.Delete(v)
            continue
        if over:
            at = [round(TO(v.GetPosition().x), 6), round(TO(v.GetPosition().y), 6)]
            bx, by = PS.Bf(at[0], at[1])
            pn = piece_pads(g, names)
            ISLAND_TIES.append(dict(net=net, at=at, board=[round(bx, 3), round(by, 3)], d=vd, drill=vdrill,
                                    islands=isl_nets, pads=pn))
            print(f"gnd_pour: {net} piece of {', '.join(pn) or 'no pad'} joined by a {vd} / {vdrill} mm via at "
                  f"({bx:.2f}, {by:.2f}) through the {'/'.join(isl_nets)} island (no spot clear of it)")
        return True
    return False


def spot_grid(ps, x0, y0, x1, y1, r, others, mfill, reach, isl, oth, step=0.05):
    """The via spots of radius r on a step grid over a piece's box (mm) that via_tie may use: the disc inside the
    piece's fill ps and inside the main group's fill on another outer layer (mfill) or a reached inner fill (reach),
    clear of other nets' fills on those layers (oth). Yields (x, y, [names of the other nets' inner islands it is in]).
    The board-wide fills are cut to the box first."""
    m = 1.0
    bx = (x0 - m, y0 - m, x1 + m, y1 + m)
    lm = [clip_box(mfill[o], *bx) for o in others]
    lr = [c for c in (clip_box(f, *bx) for f in reach) if c.OutlineCount()]
    lo = [c for c in (clip_box(oth[o], *bx) for o in others) if c.OutlineCount()]
    box = pcbnew.BOX2I(pcbnew.VECTOR2I(MM(bx[0]), MM(bx[1])), pcbnew.VECTOR2L(MM(bx[2] - bx[0]), MM(bx[3] - bx[1])))
    li = [(n, ol) for n, ol in isl if ol.BBox().Intersects(box)]
    y = y0 + r
    while y <= y1 - r:
        x = x0 + r
        while x <= x1 - r:
            pts = [pcbnew.VECTOR2I(MM(x), MM(y))] + \
                  [pcbnew.VECTOR2I(MM(x + r * math.cos(a * math.pi / 4)), MM(y + r * math.sin(a * math.pi / 4)))
                   for a in range(8)]
            if all(ps.Contains(v) for v in pts) and \
                    (any(all(f.Contains(v) for v in pts) for f in lm) or any(all(f.Contains(v) for v in pts) for f in lr)) \
                    and not any(f.Collide(pts[0], MM(r + CLR)) for f in lo):
                yield x, y, sorted({n for n, ol in li if ol.Collide(pts[0], MM(r + CLR))})
            x += step
        y += step


def pad_index(b, net):
    """{pad bounding box: 'REF.pin'} of the net's pads (groups() keeps a pad's box, not the pad)."""
    out = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) == net:
                q = p.GetBoundingBox()
                out[(q.GetX(), q.GetY(), q.GetWidth(), q.GetHeight())] = f"{fp.GetReference()}.{p.GetNumber()}"
    return out


def piece_pads(g, index):
    """The pads of piece g by name (pad_index)."""
    return sorted({index.get((q.GetX(), q.GetY(), q.GetWidth(), q.GetHeight()), "?") for kind, _l, q in g if kind == "pad"})


def save_ties(b, path=None):
    """route/gnd_island_ties.json: the join vias laid through another net's inner island this run (ISLAND_TIES) and
    the earlier runs' entries whose via is still on the board; island_vias keeps them. Returns the rows."""
    path = path or os.path.join(PS.PRJ, "route", "gnd_island_ties.json")
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
    if not (old or ISLAND_TIES):
        return []
    key = lambda x, y: (round(x * 1000), round(y * 1000))
    have = {key(TO(v.GetPosition().x), TO(v.GetPosition().y)) for v in b.GetTracks() if v.GetClass() == "PCB_VIA"}
    new = {key(*t["at"]) for t in ISLAND_TIES}
    rows = [t for t in old if key(*t["at"]) in have and key(*t["at"]) not in new] + \
           [t for t in ISLAND_TIES if key(*t["at"]) in have]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1)
    return rows


def track_to_main(b, net, g, main):
    """An orphan pad joined to the main group: power_join's A* to one of the three nearest main-group vias or pads within
    5 mm, on the pad's own layer first, then on both outer layers with a via (the piece cut off by other nets' tracks)."""
    import power_join as PJ
    names = {pcbnew.F_Cu: b.GetLayerName(pcbnew.F_Cu), pcbnew.B_Cu: b.GetLayerName(pcbnew.B_Cu)}
    both = f"{names[pcbnew.F_Cu]} - {names[pcbnew.B_Cu]}"
    goals = []
    for kind, lays, bb in main:
        if kind == "via":
            goals.append((TO(bb.GetCenter().x), TO(bb.GetCenter().y), f"Via [{net}] on {both}"))
        elif kind == "pad":
            for l in (x for x in lays if x in names):        # the A* runs on the outer layers (cs_io L2 is a plane)
                goals.append((TO(bb.GetCenter().x), TO(bb.GetCenter().y), f"Pad [{net}] on {names[l]}"))
    for kind, lays, bb in g:
        if kind != "pad":
            continue
        for l in (x for x in lays if x in names):
            px_, py_ = TO(bb.GetCenter().x), TO(bb.GetCenter().y)
            near = sorted((q for q in goals if math.hypot(q[0] - px_, q[1] - py_) <= 5.0),
                          key=lambda q: math.hypot(q[0] - px_, q[1] - py_))[:3]
            for layers in ((l, l), (pcbnew.F_Cu, pcbnew.B_Cu)):
                for q in near:
                    lays0, w0, cost0 = PJ.LAYERS, PJ.W, PJ.VIA_COST
                    PJ.LAYERS, PJ.W, PJ.VIA_COST = layers, 0.25, (1e9 if layers[0] == layers[1] else 30)
                    try:
                        ok = PJ.join(b, net, (px_, py_, f"Pad [{net}] on {names[l]}"), q, PJ.rule_area_boxes(b))
                    finally:
                        PJ.LAYERS, PJ.W, PJ.VIA_COST = lays0, w0, cost0
                    if ok:
                        return True
    return False


def main():
    path = PS.DST
    b = load_board(path)
    pours = add_pours(b)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    if os.environ.get("GND_STITCH", "1") == "0":
        # The owner's rule (2026-10-15, docs/02 section 12): stitching only after routing fully succeeds, so gate B pours
        # without it (pcb.py's routed gate B sets GND_STITCH=0 unless the board's STEP_ENV says otherwise)
        for zs in pours.values():
            for z in zs:
                z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        save_board(path, b)
        refill(path)
        print(f"pours on L1/L{len(PS.ST['names'])}: " + ", ".join(f"{net} {len(zs)} zone(s)" for net, zs in pours.items())
              + f", no stitching (GND_STITCH=0: it follows routing); saved {path}")
        return
    outer = (pcbnew.F_Cu, pcbnew.B_Cu)
    # stitching from the outer pours only, and none when this run pours no outer layer (cs_io 4-layer gate B: L2 alone)
    n = {net: (stitch(b, oz, net) if (oz := [z for z in zs if z.GetLayer() in outer]) else 0) for net, zs in pours.items()}
    for zs in pours.values():           # now drop the islands no via or pad ties to their net elsewhere
        for z in zs:
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(path, b)
    refill(path)
    # pieces the grid left apart, joined on the refilled board (the project's rules decide the fills); refilled again
    b = load_board(path)
    orph = {net: join_orphans(b, net) for net in pours}
    if any(j for j, _ in orph.values()):
        save_board(path, b)
        refill(path)
    rip = [net for net in pours if orph[net][1]]
    if rip and os.environ.get("GND_RIPUP", "1") == "1":    # gnd_ripup: routing copper taken up for a piece's via
        import gnd_ripup as GR
        for net, (j, a) in GR.main(path, tuple(rip)).items():
            orph[net] = (orph[net][0] + j, a)
        refill(path)
    save_ties(load_board(path))
    print(f"pours on L1/L{len(PS.ST['names'])}: " + ", ".join(f"{net} {len(pours[net])} zone(s), {n[net]} stitching vias, "
                                                              f"{orph[net][0]} piece(s) joined, {orph[net][1]} still apart"
                                                              for net in pours)
          + f"; zones refilled under the project's rules; saved {path}")


def refill(path):
    """The board is loaded here without its project (kio), so KiCad's python fill knows only the zone's own clearance:
    not the net classes or the .kicad_dru's rules (cs_io's 0.6 mm isolation barrier; the list 9 dry run had 72 pour
    clearance errors against the VE side). Refill once more with kicad-cli, which loads the project and its rules. The
    stitching vias are 0.5 mm inside the first fill (EDGE), so 0.7 mm from other copper, clear of the 0.6 mm rule."""
    import subprocess
    import tempfile
    import toolpaths
    rep = os.path.join(tempfile.mkdtemp(prefix="gnd_pour_"), "refill.json")
    r = subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
                        "-o", rep, path], capture_output=True, text=True)
    if r.returncode != 0 or "Saved board" not in r.stdout + r.stderr:
        raise SystemExit(f"gnd_pour: kicad-cli refill failed: {(r.stdout + r.stderr).strip()[-400:]}")


if __name__ == "__main__":
    main()
