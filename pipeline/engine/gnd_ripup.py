"""Routing stage: a pour piece still apart after gnd_pour.join_orphans (no via spot clear of other nets' copper, no
track to the main group) gets its via where the routing stage's own signal copper is all that is in the way: that
copper is taken up, the via goes in, and the nets taken up are joined again by route_finish's A*, under route_finish's
rip-up rules (never the frozen gate B copy's copper, the owner's hand routes, or the nets the finish does not route:
GND and ground nets, plane and power nets, supply rails, impedance lines, scripted and sense nets). A try is kept only
when every net taken up is joined again; otherwise the board goes back exactly as it was and the next spot is tried.
The joins use the board's own finish settings (board.py STEP_ENV["route_finish"]: join layers, window, node limit).

cs_probe route 22 (2026-11-06): C49.2's GND piece, walled in on L1 by U10's signal leads, lay over three L4 signals
(QW_SCL, QW_SDA, PT_DVDT) and two L3 ones at every via spot, so the piece stayed apart and DRC listed it unconnected.
A designer moves one of those runs half a millimetre for the via; this does the same.

cs_probe route 8 (2026-11-14): C49.2's fill was a sliver round its 0402 pad, so all 112 spots inside it sat within the
no-via-in-pad margin of the pad itself and the piece stayed apart. When no spot inside the fill is clean, two more
kinds of spot are tried, as a designer would: grown_spots() looks at the fill as it would be once a spot's own victims
are taken up (there, BN_PG's via beside the pad: the via went in its place and BN_PG was joined again), and
stub_spots() runs a short straight track (H, V or 45 degrees) from the pad out to a via beside it.

Run with KiCad's python: gnd_repair runs it after the joins (python run.py gnd_ripup [net ...], default GND)."""
import math
import os
import re
import shutil
import sys
import tempfile
import time

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import board_cfg as BC                                        # noqa: E402
import gnd_pour as GP                                         # noqa: E402
import netnames as NN                                         # noqa: E402
import power_join as PJ                                       # noqa: E402
import power_patch as PP                                      # noqa: E402
import power_stage as PS                                      # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
STEP = 0.05          # mm: the spot grid inside the piece
NEAR = 1.0           # mm: copper this far round the piece is looked at for each spot
CHECKS = 400         # spots per piece checked exactly (victims set aside), cheapest first
TRIES = int(os.environ.get("GND_RIPUP_TRIES", "6"))          # spots per piece taken up and joined again
BUDGET_S = float(os.environ.get("GND_RIPUP_S", "2400"))      # seconds for all pieces
STUB_MAX = float(os.environ.get("GND_RIPUP_STUB", "1.5"))    # mm: the longest pad-to-via track stub_spots() lays
STUB_W = float(os.environ.get("GND_RIPUP_STUB_W", "0.25"))   # mm: its width (no wider than the pad's narrow side)


def _seg_dist(x, y, t):
    ax, ay, bx, by = (TO(v) for v in (t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y))
    return GP.seg_dist(x, y, ax, ay, bx, by)


def victims_at(x, y, r, drill, net, near, movable, h2h):
    """The copper of `near` a via of radius r at (x, y) would hit (class clearance + margin, the board's hole-to-hole
    rule for vias): ([movable items hit], any fixed item hit)."""
    hit, fixed = [], False
    for t, n in near:
        clr = PP.pair_clearance(net, n) + PP.MARGIN
        if t.GetClass() == "PCB_VIA":
            px, py = TO(t.GetPosition().x), TO(t.GetPosition().y)
            d = math.hypot(x - px, y - py)
            bad = d < r + TO(t.GetWidth(pcbnew.F_Cu)) / 2 + clr or d < drill / 2 + TO(t.GetDrillValue()) / 2 + h2h
        else:
            bad = _seg_dist(x, y, t) < r + TO(t.GetWidth()) / 2 + clr
        if bad:
            if t.m_Uuid.AsString() in movable:
                hit.append(t)
            else:
                fixed = True
    return hit, fixed


def spots(b, net, g, main, gate_b):
    """Candidate via spots in piece g, cheapest first: [(over an island, nets taken up, size index, mm taken up,
    distance to the piece's pads, x, y, d, drill, island nets, [victim keys])]. A spot holds the via's disc inside the
    piece's fill and reaches the main group (its fill on the other outer layer, or an inner fill it reaches), as
    gnd_pour.via_tie asks; only movable routing copper may be in its way."""
    import route_finish as RF
    frozen = {RF.ckey(t) for t in gate_b.GetTracks()}
    hand = RF.hand_keys()
    protect = RF.protected_nets() | {NN.bare(net)}
    mfill = {l: pcbnew.SHAPE_POLY_SET() for l in GP.cu_layers()}
    for kind, lays, bb in main:
        if kind == "fill":
            for l, ps in lays.items():
                mfill[l].BooleanAdd(ps)
    reach = GP.reached_fills(main, GP.inner_fills(b, net))
    oth = GP.outer_fills(b, net)
    isl = [(NN.bare(z.GetNetname()), pcbnew.SHAPE_POLY_SET(z.Outline())) for z in b.Zones()
           if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) not in (NN.bare(net), getattr(PS, "BACKGROUND", None))
           and any(l not in (pcbnew.F_Cu, pcbnew.B_Cu) for l in z.GetLayerSet().CuStack())]
    pads = [bb for kind, lays, bb in g if kind == "pad"]
    h2h = PP.hole_gap()
    out = []
    for kind, lays, bb in g:
        if kind != "fill":
            continue
        (l, ps), = lays.items()
        others = [o for o in GP.cu_layers() if o != l]
        x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
        cx = sum(TO(q.GetCenter().x) for q in pads) / len(pads) if pads else (x0 + x1) / 2
        cy = sum(TO(q.GetCenter().y) for q in pads) / len(pads) if pads else (y0 + y1) / 2
        box = pcbnew.BOX2I(bb.GetPosition(), bb.GetSize())
        box.Inflate(MM(NEAR))
        near, movable = [], set()
        for t in b.GetTracks():
            n = NN.bare(t.GetNetname())
            if n == NN.bare(net) or not box.Intersects(t.GetBoundingBox()):
                continue
            near.append((t, n))
            if n not in protect and RF.ckey(t) not in frozen and RF.hkey(t) not in hand:
                movable.add(t.m_Uuid.AsString())
        for si, (vd, vdrill) in enumerate(GP.TIE_SIZES):
            r = vd / 2
            for x, y, over in GP.spot_grid(ps, x0, y0, x1, y1, r, others, mfill, reach, isl, oth, STEP):
                hit, fixed = victims_at(x, y, r, vdrill, net, near, movable, h2h)
                if hit and not fixed:
                    nets = sorted({NN.bare(t.GetNetname()) for t in hit})
                    mm = sum(0.0 if t.GetClass() == "PCB_VIA" else TO(t.GetLength()) for t in hit)
                    out.append((bool(over), len(nets), si, round(mm, 2), math.hypot(x - cx, y - cy), x, y, vd,
                                vdrill, over, [RF.ckey(t) for t in hit]))
    out.sort(key=lambda c: c[:5])
    return out


def _disc_ok(x, y, r, lm, lr, lo):
    """spot_grid's test without the piece's own fill: the via's disc inside the main group's fill on another outer
    layer (lm) or inside an inner fill the main group reaches (lr), and clear of other nets' fills there (lo)."""
    pts = [pcbnew.VECTOR2I(MM(x), MM(y))] + \
          [pcbnew.VECTOR2I(MM(x + r * math.cos(a * math.pi / 4)), MM(y + r * math.sin(a * math.pi / 4))) for a in range(8)]
    return (any(all(f.Contains(v) for v in pts) for f in lm) or any(all(f.Contains(v) for v in pts) for f in lr)) and \
        not any(f.Collide(pts[0], MM(r + GP.CLR)) for f in lo)


def _stub_victims(lay, ax, ay, bx, by, w, net, near, movable):
    """The copper of `near` the track (ax, ay) - (bx, by) of width w on layer lay would hit: ([movable], any fixed)."""
    hit, fixed = [], False
    for t, n in near:
        if t.GetClass() != "PCB_VIA" and t.GetLayer() != lay:
            continue
        clr = PP.pair_clearance(net, n) + PP.MARGIN
        if t.GetClass() == "PCB_VIA":
            px, py = TO(t.GetPosition().x), TO(t.GetPosition().y)
            bad = GP.seg_dist(px, py, ax, ay, bx, by) < w / 2 + TO(t.GetWidth(pcbnew.F_Cu)) / 2 + clr
        else:
            sx, sy, ex, ey = (TO(v) for v in (t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y))
            bad = _seg_seg(ax, ay, bx, by, sx, sy, ex, ey) < w / 2 + TO(t.GetWidth()) / 2 + clr
        if bad:
            if t.m_Uuid.AsString() in movable:
                hit.append(t)
            else:
                fixed = True
    return hit, fixed


def _seg_seg(ax, ay, bx, by, cx, cy, dx, dy):
    """The distance (mm) between segments ab and cd."""
    def cross(px, py, qx, qy, rx, ry):
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)
    d1, d2 = cross(ax, ay, bx, by, cx, cy), cross(ax, ay, bx, by, dx, dy)
    d3, d4 = cross(cx, cy, dx, dy, ax, ay), cross(cx, cy, dx, dy, bx, by)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 and d2 and d3 and d4:
        return 0.0
    return min(GP.seg_dist(ax, ay, cx, cy, dx, dy), GP.seg_dist(bx, by, cx, cy, dx, dy),
               GP.seg_dist(cx, cy, ax, ay, bx, by), GP.seg_dist(dx, dy, ax, ay, bx, by))


def stub_spots(b, net, g, main, gate_b):
    """The fallback when no spot inside the piece's own fill is clean: for each SMD pad of the piece, a via out on one
    of the pad's eight rays (H, V and 45 degrees from its centre), from where the via clears the pad by VIA_PAD_MARGIN
    to STUB_MAX beyond, joined to the pad by a straight track of STUB_W on the pad's layer. The via reaches the main
    group as spots() asks; only movable routing copper may be in the way of the via (every layer) or the track (its
    layer), and neither may sit under an IC body (bodies.py, NO_UNDER_BODY). Cheapest first, in spots()'s tuple with
    the track as a twelfth item: (layer, x0, y0, width)."""
    import route_finish as RF
    import bodies as BD
    frozen = {RF.ckey(t) for t in gate_b.GetTracks()}
    hand = RF.hand_keys()
    protect = RF.protected_nets() | {NN.bare(net)}
    mfill = {l: pcbnew.SHAPE_POLY_SET() for l in GP.cu_layers()}
    for kind, lays, bb in main:
        if kind == "fill":
            for l, ps in lays.items():
                mfill[l].BooleanAdd(ps)
    reach = GP.reached_fills(main, GP.inner_fills(b, net))
    oth = GP.outer_fills(b, net)
    isl = [(NN.bare(z.GetNetname()), pcbnew.SHAPE_POLY_SET(z.Outline())) for z in b.Zones()
           if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) not in (NN.bare(net), getattr(PS, "BACKGROUND", None))
           and any(l not in (pcbnew.F_Cu, pcbnew.B_Cu) for l in z.GetLayerSet().CuStack())]
    boxes = {(q.GetX(), q.GetY(), q.GetWidth(), q.GetHeight()) for kind, _l, q in g if kind == "pad"}
    pads = [p for fp in b.GetFootprints() for p in fp.Pads() if NN.bare(p.GetNetname()) == NN.bare(net)
            and not p.HasHole() and (lambda q: (q.GetX(), q.GetY(), q.GetWidth(), q.GetHeight()))(p.GetBoundingBox())
            in boxes]
    cs = BD.cores(b) if BD.enabled() else []
    h2h = PP.hole_gap()
    out = []
    for p in pads:
        lay = pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
        sh = p.GetEffectiveShape(lay)
        cx, cy = TO(p.GetPosition().x), TO(p.GetPosition().y)
        pb = p.GetBoundingBox()
        w = min(STUB_W, TO(min(pb.GetWidth(), pb.GetHeight())))
        others = [o for o in GP.cu_layers() if o != lay]
        reach_m = max(TO(pb.GetWidth()), TO(pb.GetHeight())) / 2 + STUB_MAX + 1.0
        x0, y0, x1, y1 = cx - reach_m, cy - reach_m, cx + reach_m, cy + reach_m
        lm = [GP.clip_box(mfill[o], x0, y0, x1, y1) for o in others]
        lr = [c for c in (GP.clip_box(f, x0, y0, x1, y1) for f in reach) if c.OutlineCount()]
        lo = [c for c in (GP.clip_box(oth[o], x0, y0, x1, y1) for o in others) if c.OutlineCount()]
        box = pcbnew.BOX2I(pcbnew.VECTOR2I(MM(x0), MM(y0)), pcbnew.VECTOR2L(MM(x1 - x0), MM(y1 - y0)))
        near, movable = [], set()
        for t in b.GetTracks():
            n = NN.bare(t.GetNetname())
            if n == NN.bare(net) or not box.Intersects(t.GetBoundingBox()):
                continue
            near.append((t, n))
            if n not in protect and RF.ckey(t) not in frozen and RF.hkey(t) not in hand:
                movable.add(t.m_Uuid.AsString())
        li = [(n, ol) for n, ol in isl if ol.BBox().Intersects(box)]
        for si, (vd, vdrill) in enumerate(GP.TIE_SIZES):
            r = vd / 2
            for a in range(8):
                ux, uy = math.cos(a * math.pi / 4), math.sin(a * math.pi / 4)
                s = 0.0
                while sh.Collide(pcbnew.SEG(pcbnew.VECTOR2I(MM(cx + s * ux), MM(cy + s * uy)),
                                            pcbnew.VECTOR2I(MM(cx + s * ux), MM(cy + s * uy))),
                                 MM(r + VIA_PAD_GAP)) and s < 10:
                    s += STEP
                s_end = s + STUB_MAX
                while s <= s_end:
                    x, y = cx + s * ux, cy + s * uy
                    s += STEP
                    if not _disc_ok(x, y, r, lm, lr, lo):
                        continue
                    hit, fixed = victims_at(x, y, r, vdrill, net, near, movable, h2h)
                    if fixed:
                        continue
                    h2, f2 = _stub_victims(lay, cx, cy, x, y, w, net, near, movable)
                    if f2:
                        continue
                    hit = list({t.m_Uuid.AsString(): t for t in hit + h2}.values())     # none: nothing to take up
                    if cs and _under_core(b, cs, net, lay, cx, cy, x, y, w, vd, vdrill):
                        continue
                    over = sorted({n for n, ol in li if ol.Collide(pcbnew.VECTOR2I(MM(x), MM(y)), MM(r + GP.CLR))})
                    nets = sorted({NN.bare(t.GetNetname()) for t in hit})
                    mm = sum(0.0 if t.GetClass() == "PCB_VIA" else TO(t.GetLength()) for t in hit)
                    out.append((bool(over), len(nets), si, round(mm, 2), math.hypot(x - cx, y - cy), x, y, vd,
                                vdrill, over, [RF.ckey(t) for t in hit], (lay, cx, cy, w)))
    out.sort(key=lambda c: c[:5])
    return out


VIA_PAD_GAP = 0.05 + PP.MARGIN      # mm: a stub's via clears its own pad by power_patch.VIA_PAD_MARGIN and a margin


def _shadow(t, lay, clr):
    """The copper of item t on layer lay grown by clr (mm): the room a fill gets back on lay once t is taken up."""
    ps = pcbnew.SHAPE_POLY_SET()
    if t.GetClass() == "PCB_VIA" or t.GetLayer() == lay:
        t.TransformShapeToPolygon(ps, lay, MM(clr), MM(0.005), pcbnew.ERROR_OUTSIDE)
    return ps


def grown_spots(b, net, g, main, gate_b):
    """The second fallback, round a piece whose own fill holds no clean spot (cs_probe route 8, 2026-11-14: a routing via
    of BN_PG beside C49.2 cut the pad's fill to a sliver, where run 3 had put the piece's via on the very spot that via
    took): spots up to NEAR beyond the piece's fill where the via's disc lies in that fill as it would be once the
    spot's own victims are taken up (the fill grown over their copper and its clearance, inside the pour's outline, and
    joined to the piece), and reaches the main group the same way (its fill on another outer layer, or an inner fill it
    reaches, each grown over the victims there), and not under an IC body. tied() after the refill has the last word.
    spots()'s tuple."""
    import route_finish as RF
    import bodies as BD
    frozen = {RF.ckey(t) for t in gate_b.GetTracks()}
    hand = RF.hand_keys()
    protect = RF.protected_nets() | {NN.bare(net)}
    mfill = {l: pcbnew.SHAPE_POLY_SET() for l in GP.cu_layers()}
    for kind, lays, bb in main:
        if kind == "fill":
            for l, ps in lays.items():
                mfill[l].BooleanAdd(ps)
    oth = GP.outer_fills(b, net)
    outline = {}                                          # {layer: the net's pour outline there}
    pieces = {}                                           # {inner layer: the net's fill pieces there}
    gap = {}                                              # {layer: how far the pour stands off other copper there}
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != NN.bare(net):
            continue
        for l in z.GetLayerSet().CuStack():
            outline.setdefault(l, pcbnew.SHAPE_POLY_SET()).BooleanAdd(z.Outline())
            # the zone's clearance and half its minimum width (the fill is eroded and grown by it): a shadow grown
            # by less leaves a sliver between it and the fill, and the two never merge
            gap[l] = max(gap.get(l, 0.0), TO(z.GetLocalClearance()) + TO(z.GetMinThickness()) / 2)
            if l in GP.cu_layers():
                continue
            fl = z.GetFilledPolysList(l)
            for i in range(fl.OutlineCount()):
                one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(fl.Outline(i))
                for h in range(fl.HoleCount(i)):
                    one.AddHole(fl.Hole(i, h))
                pieces.setdefault(l, []).append(one)
    reach = [(il, f) for il, fs in pieces.items() for f in GP.reached_fills(main, fs)]   # inner fills it reaches
    isl = [(NN.bare(z.GetNetname()), pcbnew.SHAPE_POLY_SET(z.Outline())) for z in b.Zones()
           if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) not in (NN.bare(net), getattr(PS, "BACKGROUND", None))
           and any(l not in (pcbnew.F_Cu, pcbnew.B_Cu) for l in z.GetLayerSet().CuStack())]
    pads = [bb for kind, lays, bb in g if kind == "pad"]
    cs = BD.cores(b) if BD.enabled() else []
    h2h = PP.hole_gap()
    out = []
    for kind, lays, bb in g:
        if kind != "fill":
            continue
        (l, ps), = lays.items()
        others = [o for o in GP.cu_layers() if o != l]
        x0, y0, x1, y1 = (TO(bb.GetLeft()) - NEAR, TO(bb.GetTop()) - NEAR, TO(bb.GetRight()) + NEAR,
                          TO(bb.GetBottom()) + NEAR)
        cx = sum(TO(q.GetCenter().x) for q in pads) / len(pads) if pads else (x0 + x1) / 2
        cy = sum(TO(q.GetCenter().y) for q in pads) / len(pads) if pads else (y0 + y1) / 2
        m = 1.0
        clip = (x0 - m, y0 - m, x1 + m, y1 + m)
        lm = {o: GP.clip_box(mfill[o], *clip) for o in others}
        lr = [(il, GP.clip_box(f, *clip)) for il, f in reach]
        lo = [c for c in (GP.clip_box(oth[o], *clip) for o in others) if c.OutlineCount()]
        own = {o: GP.clip_box(outline[o], *clip) for o in outline}
        box = pcbnew.BOX2I(pcbnew.VECTOR2I(MM(clip[0]), MM(clip[1])), pcbnew.VECTOR2L(MM(clip[2] - clip[0]),
                                                                                       MM(clip[3] - clip[1])))
        near, movable = [], set()
        for t in b.GetTracks():
            n = NN.bare(t.GetNetname())
            if n == NN.bare(net) or not box.Intersects(t.GetBoundingBox()):
                continue
            near.append((t, n))
            if n not in protect and RF.ckey(t) not in frozen and RF.hkey(t) not in hand:
                movable.add(t.m_Uuid.AsString())
        li = [(n, ol) for n, ol in isl if ol.BBox().Intersects(box)]
        memo = {}

        def grown(hit):
            """{layer: (grown fill of the piece on l, [grown main fills elsewhere], [grown inner fills])} for one victim
            set: each fill with the victims' shadows added, cut to the pour's outline."""
            key = frozenset(t.m_Uuid.AsString() for t in hit)
            if key in memo:
                return memo[key]
            def add(base, lay, lim):
                outp = pcbnew.SHAPE_POLY_SET(base)
                for t in hit:
                    sh = _shadow(t, lay, max(gap.get(lay, 0.0), PP.pair_clearance(net, NN.bare(t.GetNetname())))
                                 + PP.MARGIN)
                    if sh.OutlineCount():
                        outp.BooleanAdd(sh)
                if lim is not None:
                    outp.BooleanIntersection(lim)
                return outp
            mine = add(ps, l, own.get(l))
            # keep the outlines that hold the piece's own fill: a shadow apart from it joins nothing
            keep = pcbnew.SHAPE_POLY_SET()
            for i in range(mine.OutlineCount()):
                one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(mine.Outline(i))
                for h in range(mine.HoleCount(i)):
                    one.AddHole(mine.Hole(i, h))
                both = pcbnew.SHAPE_POLY_SET(one)
                both.BooleanIntersection(ps)
                if both.OutlineCount():
                    keep.BooleanAdd(one)
            mains = [add(lm[o], o, own.get(o)) for o in others if o in own]
            inners = [add(f, il, own.get(il)) for il, f in lr]
            memo[key] = (keep, mains, inners)
            return memo[key]
        for si, (vd, vdrill) in enumerate(GP.TIE_SIZES):
            r = vd / 2
            y = y0 + r
            while y <= y1 - r:
                x = x0 + r
                while x <= x1 - r:
                    xx, yy = x, y
                    x += STEP
                    c0 = pcbnew.VECTOR2I(MM(xx), MM(yy))
                    if l in own and not own[l].Contains(c0):
                        continue
                    hit, fixed = victims_at(xx, yy, r, vdrill, net, near, movable, h2h)
                    if fixed or not hit:
                        continue                   # no victims: spots() and join_orphans had that spot already
                    pts = [c0] + [pcbnew.VECTOR2I(MM(xx + r * math.cos(a * math.pi / 4)),
                                                  MM(yy + r * math.sin(a * math.pi / 4))) for a in range(8)]
                    if all(ps.Contains(v) for v in pts):
                        continue                   # inside the fill as it stands: spots()'s own
                    keep, mains, inners = grown(hit)
                    if not all(keep.Contains(v) for v in pts):
                        continue
                    if not (any(all(f.Contains(v) for v in pts) for f in mains) or
                            any(all(f.Contains(v) for v in pts) for f in inners)):
                        continue
                    if any(f.Collide(c0, MM(r + GP.CLR)) for f in lo):
                        continue
                    if cs and BD.hits(cs, [_via(b, net, xx, yy, vd, vdrill)], net):
                        continue                   # under an IC body (bodies.py, NO_UNDER_BODY)
                    over = sorted({n for n, ol in li if ol.Collide(c0, MM(r + GP.CLR))})
                    nets = sorted({NN.bare(t.GetNetname()) for t in hit})
                    mm = sum(0.0 if t.GetClass() == "PCB_VIA" else TO(t.GetLength()) for t in hit)
                    out.append((bool(over), len(nets), si, round(mm, 2), math.hypot(xx - cx, yy - cy), xx, yy, vd,
                                vdrill, over, [RF.ckey(t) for t in hit]))
                y += STEP
    out.sort(key=lambda c: c[:5])
    return out


def _via(b, net, x, y, vd, vdrill):
    """A through via of net at (x, y), not added to the board."""
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(vd)); v.SetDrill(MM(vdrill)); v.SetNet(NN.find(b, net))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    return v


def _stub_items(b, net, x, y, vd, vdrill, stub):
    """A via at (x, y) and its track to the pad's centre (stub = (layer, x0, y0, width)), not added to the board."""
    lay, sx, sy, w = stub
    v = _via(b, net, x, y, vd, vdrill)
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(sx), MM(sy))); t.SetEnd(pcbnew.VECTOR2I(MM(x), MM(y)))
    t.SetWidth(MM(w)); t.SetLayer(lay); t.SetNet(NN.find(b, net))
    return v, t


def _under_core(b, cs, net, lay, sx, sy, x, y, w, vd, vdrill):
    """True when the stub's via or track would sit under an IC body (bodies.hits)."""
    import bodies as BD
    v, t = _stub_items(b, net, x, y, vd, vdrill, (lay, sx, sy, w))
    return bool(BD.hits(cs, [v, t], net))


AWAY = pcbnew.VECTOR2I(MM(900), MM(900))       # the victims' offset while a spot is checked (int32 nm)


def piece_key(g):
    """A piece across reloads: its pads' boxes (pads do not move), else its items' boxes."""
    return tuple(sorted((q.GetX(), q.GetY()) for kind, _l, q in g if kind == "pad")) or \
        tuple(sorted((q.GetX(), q.GetY(), q.GetWidth()) for _k, _l, q in g))


def exact_ok(b, net, x, y, vd, vdrill, keys, stub=None):
    """The via at (x, y), and its track to the pad when stub is given (stub_spots), pass power_patch.exact_violations
    with the victims moved far off the board (and back)."""
    import route_finish as RF
    vic = [t for t in b.GetTracks() if RF.ckey(t) in keys]
    for t in vic:
        t.Move(AWAY)
    new = list(_stub_items(b, net, x, y, vd, vdrill, stub)) if stub else [_via(b, net, x, y, vd, vdrill)]
    for it in new:
        b.Add(it)
    try:
        return not PP.exact_violations(b, new, net)
    finally:
        for it in new:
            b.Delete(it)
        for t in vic:
            t.Move(pcbnew.VECTOR2I(-AWAY.x, -AWAY.y))


def tied(b, net, pk):
    """The pour piece holding the pads pk (piece_key) belongs to the net's main group, or reaches an inner fill the main
    group reaches (gnd_pour.plane_tied), on the board as filled."""
    gs = GP.groups(b, net)
    g = next((g for g in gs if set(pk) <= {(q.GetX(), q.GetY()) for kind, _l, q in g if kind == "pad"}), None)
    if g is None:
        return False
    fills = GP.inner_fills(b, net)
    return g is gs[0] or bool(fills and GP.plane_tied(g, gs[0], fills))


def sweep(pcb, nets):
    """The stubs a cut leaves (a track end or a via of a net taken up that now joins nothing, kicad-cli DRC's
    track_dangling / via_dangling): removed round after round, as dangling.py sweeps the routing stage's own copper;
    the frozen gate B copy's copper stays, and a via goes only once its tracks meet without it (dangling.junction_ok).
    cs_probe route 22: the cut of PT_DVDT's L4 run left its two 45-degree end pieces (0.07 and 0.21 mm). Returns how
    many items went."""
    import dangling as DG
    frozen = DG.frozen_copper()
    n = 0
    for _ in range(DG.ROUNDS):
        want = set()
        for _k, u, d in DG.dangling(DG.drc(pcb)):
            m = re.search(r"\[([^\]]+)\]", d)
            if u and m and NN.bare(m.group(1)) in nets:
                want.add(u)
        if not want:
            break
        b = load_board(pcb)
        k = 0
        for t in list(b.GetTracks()):
            if t.m_Uuid.AsString() in want and DG.copper_key(t) not in frozen and \
                    (t.GetClass() != "PCB_VIA" or DG.junction_ok(b, t)):
                b.Delete(t)
                k += 1
        if not k:
            break
        save_board(pcb, b)
        n += k
    return n


def attempt(pcb, net, cand, gate_b, tmp, pk=()):
    """Take the spot's victims up, lay the via, join the victims' nets again (route_finish's A*, two rounds per pair),
    refill under the project's rules and check the piece is tied (a new run on the piece's own layer could cut it off
    the via). True when every net taken up is joined and the piece is tied (the board on disk is then the new one);
    False leaves the caller to put the board back."""
    import route_finish as RF
    import bodies as BD
    import zone_clear as ZC
    _o, _n, _si, _mm, _d, x, y, vd, vdrill, over, keys = cand[:11]
    stub = cand[11] if len(cand) > 11 else None
    b = load_board(pcb)
    vic = [t for t in b.GetTracks() if RF.ckey(t) in keys]
    if len(vic) != len(keys):
        return False
    vnets = sorted({NN.bare(t.GetNetname()) for t in vic})
    for t in vic:
        grp = t.GetParentGroup()
        if grp is not None:
            grp.RemoveItem(t)
        b.Delete(t)
    new = list(_stub_items(b, net, x, y, vd, vdrill, stub)) if stub else [_via(b, net, x, y, vd, vdrill)]
    for it in new:
        it.SetLocked(True)
        b.Add(it)
    if PP.exact_violations(b, new, net):
        return False
    save_board(pcb, b)
    vd2, vh2 = RF.via_size()
    zones = ZC.power_zones(gate_b)
    strips = RF.strip_keep(gate_b, vd2 / 2)
    prs = RF.pairs(PP.drc_nets(pcb, set(vnets), os.path.join(tmp, "drc.json")))
    b = load_board(pcb)
    had = {t.m_Uuid.AsString() for t in b.GetTracks()}
    keep = PP.keepouts(b)
    cores = BD.cores(b) if BD.enabled() else None
    for n2, (a2, c2) in sorted(prs, key=lambda pr: abs(pr[1][0][0] - pr[1][1][0]) + abs(pr[1][0][1] - pr[1][1][1])):
        ok = False
        for rnd in (1, 2):
            RF.setup_pair(b, n2, a2, c2, rnd, zones, strips, cores, vd2, vh2)
            if PJ.join(b, n2, a2, c2, keep) or RF.corridor_join(b, n2, a2, c2, keep):
                ok = True
                break
        if not ok:
            print(f"  gnd rip-up: {n2} not joined again ({a2[2][:36]} -> {c2[2][:36]})")
            return False
    # the joins' own copper is locked, as route_finish locks what it lays; nothing else changes (the stitching and join
    # vias stay free for gnd_tidy's rules)
    for t in b.GetTracks():
        if t.m_Uuid.AsString() not in had:
            t.SetLocked(True)
    save_board(pcb, b)
    if RF.pairs(PP.drc_nets(pcb, set(vnets), os.path.join(tmp, "drc.json"))):
        return False
    GP.refill(pcb)
    if sweep(pcb, set(vnets)):
        GP.refill(pcb)
        if RF.pairs(PP.drc_nets(pcb, set(vnets), os.path.join(tmp, "drc.json"))):
            return False
    if pk and not tied(load_board(pcb), net, pk):
        print("  gnd rip-up: the piece is still apart after the refill")
        return False
    return True


def main(pcb, nets=("GND",)):
    """Each piece of each net still apart: up to TRIES spots taken up and joined again, cheapest first. Returns
    {net: (joined, still apart)}."""
    flags = (PP.ESCAPE, PP.STRAIGHTEN, PJ.STRAIGHTEN, dict(PJ.DIRF), PJ.MAX_NODES)
    # the board's own finish settings (board.py STEP_ENV["route_finish"]: its join layers, window, node limit): the
    # nets taken up are joined again as the finish joins them (cs_probe's inner signal layers: a cut L4 run has both
    # ends on L4, which the A* on the outer layers alone cannot start from)
    env0 = dict(os.environ)
    for k, v in ((BC.get("STEP_ENV") or {}).get("route_finish") or {}).items():
        os.environ.setdefault(k, str(v))
    import route_finish as RF                   # sets the finish's own power_join flags at import (put back below)
    RF.FINISH_PAD = float(os.environ.get("FINISH_PAD", RF.FINISH_PAD))
    PJ.MAX_NODES = int(os.environ.get("ASTAR_MAX_NODES", PJ.MAX_NODES))
    RF.set_dirs()
    gb = os.path.join(PS.PRJ, "gateB", f"{BC.NAME}_power.kicad_pcb")
    if not os.path.exists(gb):
        print("gnd rip-up: no frozen gate B copy to tell the routing stage's copper by: skipped")
        os.environ.clear()
        os.environ.update(env0)
        return {}
    gate_b = load_board(gb)
    tmp = tempfile.mkdtemp(prefix="gnd_ripup_")
    backup = os.path.join(tmp, "before.kicad_pcb")
    t0 = time.time()
    res = {}
    for net in nets:
        joined = apart = 0
        done_at = set()
        while True:
            b = load_board(pcb)
            gs = GP.groups(b, net)
            if len(gs) < 2:
                break
            main_g = gs[0]
            fills = GP.inner_fills(b, net)
            left = [g for g in gs[1:] if not (fills and GP.plane_tied(g, main_g, fills))]
            left = [g for g in left if piece_key(g) not in done_at]
            if not left:
                break
            g = left[0]
            done_at.add(piece_key(g))
            names = ", ".join(GP.piece_pads(g, GP.pad_index(b, net))) or "no pad"
            if time.time() - t0 > BUDGET_S:
                apart += 1
                print(f"gnd rip-up: {net} piece of {names} not tried (GND_RIPUP_S {BUDGET_S:g} s spent)")
                continue
            pk = piece_key(g) if any(k == "pad" for k, _l, _q in g) else ()

            def clean(cands):
                ok_c = []
                for c in cands[:CHECKS]:
                    if exact_ok(b, net, c[5], c[6], c[7], c[8], set(c[10]), c[11] if len(c) > 11 else None):
                        ok_c.append(c)
                        if len(ok_c) >= TRIES:
                            break
                return ok_c

            def tried(ok_c):
                for c in ok_c:
                    if c[0]:
                        import local_links as LL
                        if LL.via_necks(b, net, [(c[5], c[6], c[7] / 2)],
                                        [(t["at"][0], t["at"][1], t["d"] / 2) for t in GP.ISLAND_TIES],
                                        items_only=True):
                            continue
                    shutil.copyfile(pcb, backup)
                    try:
                        ok = attempt(pcb, net, c, gate_b, tmp, pk)
                    except (Exception, SystemExit) as e:      # whatever went wrong, the board goes back as it was
                        print(f"  gnd rip-up: {type(e).__name__}: {e}; the board is put back as it was")
                        ok = False
                    if ok:
                        return c
                    shutil.copyfile(backup, pcb)
                return None
            cands = spots(b, net, g, main_g, gate_b)       # b and g stay as loaded: each try works on the disk copy
            ok_c = clean(cands)
            kept = tried(ok_c)
            more = []
            if kept is None:
                # no clean spot inside the fill as it stands: the fill as it would grow once a spot's own victims are
                # taken up (grown_spots)
                gc = grown_spots(b, net, g, main_g, gate_b)
                ok_g = clean(gc)
                more.append(("spot(s) in the fill as it would grow", gc, ok_g))
                kept = tried(ok_g)
            if kept is None and pk:
                # then a short track from the pad out to a via beside it (stub_spots)
                sc = stub_spots(b, net, g, main_g, gate_b)
                ok_s = clean(sc)
                more.append(("pad-to-via track(s)", sc, ok_s))
                kept = tried(ok_s)
            if kept is None:
                apart += 1
                print(f"gnd rip-up: {net} piece of {names} still apart ({len(cands)} spot(s) with only routing copper "
                      f"in the way, {len(ok_c)} clean once it is taken up"
                      + "".join(f"; {len(f)} {what}, {len(c)} clean" for what, f, c in more) + ")")
                continue
            joined += 1
            _o, nn, _si, mm, _d, x, y, vd, vdrill, over, keys = kept[:11]
            stub = kept[11] if len(kept) > 11 else None
            bx, by = PS.Bf(x, y)
            vn = sorted({k[1] for k in keys})
            if over:
                b2 = load_board(pcb)
                at = next(([round(TO(t.GetPosition().x), 6), round(TO(t.GetPosition().y), 6)] for t in b2.GetTracks()
                           if t.GetClass() == "PCB_VIA" and abs(TO(t.GetPosition().x) - x) < 1e-4
                           and abs(TO(t.GetPosition().y) - y) < 1e-4), [round(x, 6), round(y, 6)])
                GP.ISLAND_TIES.append(dict(net=net, at=at, board=[round(bx, 3), round(by, 3)], d=vd, drill=vdrill,
                                           islands=over, pads=names.split(", ")))
            took = (f" after {len(keys)} routing item(s) of {', '.join(vn)} ({mm:g} mm) were taken up; joined again"
                    if keys else " (nothing in the way)")
            print(f"gnd rip-up: {net} piece of {names} joined by a {vd} / {vdrill} mm via at ({bx:.2f}, {by:.2f})"
                  + (f" and a {math.hypot(x - stub[1], y - stub[2]):.2f} mm x {stub[3]:g} mm track from the pad"
                     if stub else "")
                  + (f" through the {'/'.join(over)} island" if over else "") + took)
        res[net] = (joined, apart)
    PP.ESCAPE, PP.STRAIGHTEN, PJ.STRAIGHTEN = flags[:3]
    PJ.DIRF.clear()
    PJ.DIRF.update(flags[3])
    PJ.MAX_NODES = flags[4]
    os.environ.clear()
    os.environ.update(env0)
    return res


if __name__ == "__main__":
    r = main(PS.DST, tuple(sys.argv[1:]) or ("GND",))
    GP.refill(PS.DST)
    b = load_board(PS.DST)
    GP.save_ties(b)
    print("gnd rip-up: " + (", ".join(f"{n} {j} joined, {a} still apart" for n, (j, a) in r.items()) or "nothing to do"))
