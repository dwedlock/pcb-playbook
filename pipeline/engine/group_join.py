"""Gate B (list 10): joins for the power nets the DRC still lists as open after the pours, ties and links. The DRC names a
zone by its anchor corner, not by the gap, so for a pair of pour pieces power_join's A* started and ended at the same
point and gave up ("blocked"): 3V3_SENS, CC_VDD, 3V3_NFC and NFC_TVDD stayed open in every scratch run. Here each open
net's copper (pads, tracks, vias, every zone fill piece, on every layer) is grouped by real overlap, and each group
apart from the largest is joined to it with power_join's A* from the two groups' nearest points (outer layers; a group
on an inner layer only is reached by a via into it), checked exactly as power_join checks. cs_core: run_gate_b.sh after
pour_ties, before lock_all. KiCad python."""
import math
import os
import sys

import numpy as np

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import pcbnew                                                  # noqa: E402
from kio import load_board, save_board                         # noqa: E402
import bodies as BD                                            # noqa: E402
import netnames as NN                                          # noqa: E402
import power_join as PJ                                        # noqa: E402
import power_patch as PP                                       # noqa: E402
import power_stage as PS                                       # noqa: E402

TO = pcbnew.ToMM
MAX_PTS = 400                  # outline points per item at most (subsampled)
LAYER_JUMP = 3.0               # mm added to a candidate pair that changes outer layer (a via)
PAD = 4.0                      # mm: the A* window round the pair's two ends
OPEN_PAD = 8.0                 # mm: the window of the retry from open copper (open_retry)
OPEN_TRIES = 4                 # open-copper pairs the retry tries at most, the nearest for each pair of layers


def items_of(b, net, cu):
    """(label, {layer: SHAPE_POLY_SET}, bbox) of every copper item of `net`; a THT pad or a via spans its layers."""
    out = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if NN.bare(p.GetNetname()) != net:
                continue
            d = {}
            for l in cu:
                if p.IsOnLayer(l) and (p.FlashLayer(l) or p.HasHole()):
                    ps = pcbnew.SHAPE_POLY_SET()
                    p.TransformShapeToPolygon(ps, l if p.FlashLayer(l) else pcbnew.F_Cu, 0, 5000, pcbnew.ERROR_OUTSIDE)
                    d[l] = ps
            out.append((f"Pad {p.GetNumber()} [{net}] of {fp.GetReference()}" + (" PTH" if p.HasHole() else ""), d))
    for t in b.GetTracks():
        if NN.bare(t.GetNetname()) != net:
            continue
        d = {}
        if t.GetClass() == "PCB_VIA":
            a, z = cu.index(t.TopLayer()), cu.index(t.BottomLayer())
            for l in cu[a:z + 1]:
                ps = pcbnew.SHAPE_POLY_SET()
                t.TransformShapeToPolygon(ps, cu[a], 0, 5000, pcbnew.ERROR_OUTSIDE)
                d[l] = ps
            out.append((f"Via [{net}]", d))
        else:
            ps = pcbnew.SHAPE_POLY_SET()
            t.TransformShapeToPolygon(ps, t.GetLayer(), 0, 5000, pcbnew.ERROR_OUTSIDE)
            out.append((f"Track [{net}] on {b.GetLayerName(t.GetLayer())}", {t.GetLayer(): ps}))
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != net:
            continue
        for l in z.GetLayerSet().Seq():
            if l not in cu or not z.HasFilledPolysForLayer(l):
                continue
            f = z.GetFilledPolysList(l)
            for i in range(f.OutlineCount()):
                ps = pcbnew.SHAPE_POLY_SET()
                ps.AddOutline(f.Outline(i))
                for h in range(f.HoleCount(i)):
                    ps.AddHole(f.Hole(i, h))
                out.append((f"Zone [{net}] on {b.GetLayerName(l)}", {l: ps}))
    return out


def groups(items):
    n = len(items)
    par = list(range(n))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    boxes = [{l: ps.BBox() for l, ps in d.items()} for _, d in items]
    for i in range(n):
        for j in range(i + 1, n):
            if find(i) == find(j):
                continue
            for l, a in items[i][1].items():
                bj = items[j][1].get(l)
                if bj is None or not boxes[i][l].Intersects(boxes[j][l]):
                    continue
                c = pcbnew.SHAPE_POLY_SET(a)
                c.BooleanIntersection(bj)
                if c.OutlineCount():
                    par[find(i)] = find(j)
                    break
    gs = {}
    for i in range(n):
        gs.setdefault(find(i), []).append(i)
    return sorted(gs.values(), key=lambda g: (-sum(items[i][0].startswith("Pad") for i in g), -len(g)))


def points(items, g, outer):
    """(x, y, layer, desc) candidate ends of a group: outline points of its items on the outer layers, or (inner only)
    one point per inner-layer item, as an A* goal reached by a via."""
    pts = []
    for i in g:
        desc, d = items[i]
        for l, ps in d.items():
            if l not in outer and not (desc.startswith("Zone") and l not in outer):
                continue
            for k in range(ps.OutlineCount()):
                o = ps.Outline(k)
                step = max(1, o.PointCount() // MAX_PTS)
                for v in range(0, o.PointCount(), step):
                    p = o.CPoint(v)
                    pts.append((TO(p.x), TO(p.y), l, desc if " on " in desc or desc.startswith("Via") or "PTH" in desc
                                else f"{desc} on {PJ.LNAME_R.get(l, '')}"))
    return pts


import vias                                 # noqa: E402  fit(): no via under the board's VIA_MIN_HOLE
VIA_D, VIA_DRILL = vias.fit(0.45, 0.2)


def violations(b, items, net):
    """power_patch's exact check of new copper (KEEP's rule areas and boxes too), and with board.NO_UNDER_BODY no new
    track or via under an IC's body (power_join.CORES, bodies.hits): the check of every join laid here but the A*'s,
    which power_join checks the same way."""
    return PP.exact_violations(b, items, net, keep=KEEP) + (BD.hits(PJ.CORES, items, net) if PJ.CORES else [])


def direct(b, net, a, c, ni):
    """A straight track between two same-layer ends at most 1.5 mm apart (the CC1101's pin 4 piece was 0.07 mm from
    its cap), widest first; checked exactly. True if laid."""
    if a[2] != c[2] or math.hypot(a[0] - c[0], a[1] - c[1]) > 1.5:
        return False
    for w in (0.25, 0.2, 0.15):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(c[0]), pcbnew.FromMM(c[1])))
        t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(a[2]); t.SetNet(ni)
        b.Add(t)
        if not violations(b, [t], net):
            t.SetLocked(True)
            return True
        b.Delete(t)
    return False


def stub_via(b, net, gpts, inner, ni):
    """A short stub from one of the group's outer-layer points to a via that lands in the main group's inner-layer fill
    (its L5 island): for a piece boxed in on its own layer (the CC1101's pin 9, between the XO1 and XO2 lines)."""
    for x, y, lay, _d in gpts[::max(1, len(gpts) // 60)]:
        for r in (0.35, 0.5, 0.65, 0.8, 1.0, 1.2):
            for k in range(16):
                vx, vy = x + r * math.cos(k * math.pi / 8), y + r * math.sin(k * math.pi / 8)
                ring = [(vx, vy)] + [(vx + (VIA_D / 2 + 0.1) * math.cos(q * math.pi / 4),
                                      vy + (VIA_D / 2 + 0.1) * math.sin(q * math.pi / 4)) for q in range(8)]
                if not all(inner.Contains(pcbnew.VECTOR2I(pcbnew.FromMM(px), pcbnew.FromMM(py))) for px, py in ring):
                    continue
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy)))
                v.SetWidth(pcbnew.FromMM(VIA_D)); v.SetDrill(pcbnew.FromMM(VIA_DRILL)); v.SetNet(ni)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))); t.SetEnd(v.GetPosition())
                t.SetWidth(pcbnew.FromMM(0.15)); t.SetLayer(lay); t.SetNet(ni)
                b.Add(v); b.Add(t)
                if not violations(b, [v, t], net):
                    v.SetLocked(True); t.SetLocked(True)
                    return (vx, vy)
                b.Delete(t); b.Delete(v)
    return None


def union(items, grp):
    """{layer: SHAPE_POLY_SET} of a group's copper."""
    u = {}
    for i in grp:
        for l, ps in items[i][1].items():
            u.setdefault(l, pcbnew.SHAPE_POLY_SET()).BooleanAdd(ps)
    return u


def overlap_via(b, net, items, g, m, ni):
    """A via where one group's copper on one layer lies over the other's on another layer (an L6 trunk piece over the
    L5 island it was meant to feed, 3V3_SENS at the ADC): inside both, with room for the via's pad, checked exactly.
    (x, y) if laid."""
    A, M = union(items, g), union(items, m)
    for la, pa in A.items():
        for lb, pm in M.items():
            if la == lb:
                continue
            c = pcbnew.SHAPE_POLY_SET(pa)
            c.BooleanIntersection(pm)
            if not c.OutlineCount():
                continue
            c.Inflate(-pcbnew.FromMM(VIA_D / 2 + 0.02), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, pcbnew.FromMM(0.005))
            for k in range(c.OutlineCount()):
                o = c.Outline(k)
                bb = o.BBox()
                st = max(pcbnew.FromMM(0.1), max(bb.GetWidth(), bb.GetHeight()) // 16)
                cand = [(bb.Centre().x, bb.Centre().y)] + [(x, y) for x in range(bb.GetLeft(), bb.GetRight() + 1, st)
                                                           for y in range(bb.GetTop(), bb.GetBottom() + 1, st)]
                cx, cy = cand[0]
                for x, y in sorted(cand, key=lambda q: math.hypot(q[0] - cx, q[1] - cy))[:150]:
                    if not c.Contains(pcbnew.VECTOR2I(int(x), int(y))):
                        continue
                    v = pcbnew.PCB_VIA(b)
                    v.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
                    v.SetWidth(pcbnew.FromMM(VIA_D)); v.SetDrill(pcbnew.FromMM(VIA_DRILL)); v.SetNet(ni)
                    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                    b.Add(v)
                    if not violations(b, [v], net):
                        v.SetLocked(True)
                        return (TO(x), TO(y))
                    b.Delete(v)
    return None


BRIDGE_MAX = 8.0         # mm: longest bridge track
BRIDGE_VIAS = 24         # clear via spots kept per side


def via_spots(b, net, zones, near, ni, n=BRIDGE_VIAS):
    """Up to n spots, nearest `near` first, where a DC via (0.45/0.2) sits inside the group's zone fill on some layer
    and passes the exact check on its own: [(x, y, via)] with the via on the board (unlocked)."""
    out = []
    for l, ps in zones.items():
        c = pcbnew.SHAPE_POLY_SET(ps)
        c.Inflate(-pcbnew.FromMM(VIA_D / 2 + 0.05), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, pcbnew.FromMM(0.005))
        st = pcbnew.FromMM(0.25)
        win = pcbnew.FromMM(BRIDGE_MAX)
        for k in range(c.OutlineCount()):
            bb = c.Outline(k).BBox()
            x0, x1 = max(bb.GetLeft(), near[0] - win), min(bb.GetRight(), near[0] + win)
            y0, y1 = max(bb.GetTop(), near[1] - win), min(bb.GetBottom(), near[1] + win)
            out += [(x, y) for x in range(x0, x1 + 1, st) for y in range(y0, y1 + 1, st)
                    if c.Contains(pcbnew.VECTOR2I(x, y))]
    out.sort(key=lambda q: math.hypot(q[0] - near[0], q[1] - near[1]))
    spots = []
    for x, y in out:
        if len(spots) >= n:
            break
        if any(math.hypot(x - sx, y - sy) < pcbnew.FromMM(0.5) for sx, sy, _ in spots):
            continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(x, y))
        v.SetWidth(pcbnew.FromMM(VIA_D)); v.SetDrill(pcbnew.FromMM(VIA_DRILL)); v.SetNet(ni)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        b.Add(v)
        if violations(b, [v], net):
            b.Delete(v)
            continue
        spots.append((x, y, v))
    return spots


def bridge(b, net, items, g, m, a, c, ni, outer):
    """Two vias and a straight outer-layer track: one via inside group g's zone fill, one inside the main group's, on any
    layers, for a piece that reaches the main group on no single layer (3V3_SENS: the ADC side's L6 pour, cut off from
    the ADC's L5 island by the VBUS_CHG trunk). Shortest pair first, 0.3 then 0.2 mm, checked exactly. Text if laid."""
    zg = union(items, [i for i in g if items[i][0].startswith("Zone")])
    zm = union(items, [i for i in m if items[i][0].startswith("Zone")])
    if not zg or not zm:
        return None
    A = via_spots(b, net, zg, (pcbnew.FromMM(c[0]), pcbnew.FromMM(c[1])), ni)
    M = via_spots(b, net, zm, (pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])), ni)
    found = None
    pairs = sorted(((math.hypot(p[0] - q[0], p[1] - q[1]), p, q) for p in A for q in M), key=lambda t: t[0])
    for d, p, q in pairs:
        if d > pcbnew.FromMM(BRIDGE_MAX) or found:
            break
        for lay in sorted(outer):
            for w in (0.3, 0.2):
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(pcbnew.VECTOR2I(p[0], p[1])); t.SetEnd(pcbnew.VECTOR2I(q[0], q[1]))
                t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(lay); t.SetNet(ni)
                b.Add(t)
                if not violations(b, [t], net):
                    found = (p, q, t, lay, w)
                    break
                b.Delete(t)
            if found:
                break
    for x, y, v in A + M:
        if not found or v not in (found[0][2], found[1][2]):
            b.Delete(v)
    if not found:
        return None
    p, q, t, lay, w = found
    for it in (p[2], q[2], t):
        it.SetLocked(True)
    f = lambda z: f"({TO(z[0]) - PS.BX0:.2f}, {PS.BY0 + PS.H - TO(z[1]):.2f})"
    return f"vias at {f(p)} and {f(q)}, {w} mm on {b.GetLayerName(lay)}, {TO(int(math.hypot(p[0] - q[0], p[1] - q[1]))):.2f} mm"


KEEP = None     # main(): power_patch.keepouts(b), boxes with their allow sets too (list 11 item 21)


def main():
    pairs = PJ.drc_pairs()
    nets = sorted({net for net, _ in pairs})
    if not nets:
        print("group joins: no open power pairs")
        return
    b = load_board(PS.DST)
    PJ.LNAME.clear()
    PJ.LNAME.update(PJ.layer_names(b))
    PJ.LNAME_R = {v: k for k, v in PJ.LNAME.items()}
    cu = list(b.GetEnabledLayers().CuStack())
    outer = set(PJ.LAYERS)
    global KEEP
    keep = KEEP = PP.keepouts(b)
    PJ.CORES = BD.cores(b) if BD.enabled() else None    # board.NO_UNDER_BODY: no join under an IC's body (bodies.py)
    ok, bad = [], []
    for net in nets:
        items = items_of(b, net, cu)
        gs = groups(items)
        if len(gs) < 2:
            continue
        main_g = list(gs[0])
        rest = [list(g) for g in gs[1:]]
        # passes until nothing more joins: a piece joined to the main group lets the next one reach it through it
        # (3V3_SENS: U12's trunk ends in the ADC side's pour, which reaches the ADC's island only by a bridge)
        tried = {}
        while rest:
            done = [g for g in rest if join_one(b, net, items, g, main_g, outer, keep, ok, tried)]
            if not done:
                break
            for g in done:
                rest.remove(g)
                main_g += g
        for g in rest:
            bad.append(tried.get(id(g), f"{net}: group of {len(g)} item(s)"))
    save_board(PS.DST, b)
    if ok:
        from pour_ties import refill               # kicad-cli, under the board's rules (KiCad python's filler loads none)
        refill(PS.DST)
    print(f"group joins: {len(ok)} joined, {len(bad)} not")
    for ln in ok:
        print("   joined", ln)
    for ln in bad:
        print("   NOT joined", ln)


def join_one(b, net, items, g, main_g, outer, keep, ok, tried):
    """Join group g to the main group: a straight track, a via where they overlap on two layers, a stub and via into
    the main group's inner fill, a two-via bridge, or power_join's A* (only for a group with pads: a bare piece is
    pour, and the dangling and island removal take it), first from the two groups' nearest points, then from their
    open copper (open_retry). True if joined; tried[id(g)] holds the last failure."""
    main_pts = points(items, main_g, outer)
    gp = points(items, g, outer)
    outer_g = [p for p in gp if p[2] in outer]
    outer_m = [p for p in main_pts if p[2] in outer]
    if not outer_g and not outer_m:
        tried[id(g)] = f"{net}: both groups on inner layers only"
        return False
    # the end on an outer layer starts the A*; an inner-layer group is the goal (a via into it)
    src, dst = (outer_g, main_pts) if outer_g else (outer_m, gp)
    r = nearest(src, dst)
    if r is None:
        tried[id(g)] = f"{net}: no end to start from"
        return False
    a, c = r[:2]
    window(a, c, PAD)
    what = f"{net}: {a[3][:34]} ({a[0] - PS.BX0:.2f}, {PS.BY0 + PS.H - a[1]:.2f}) -> {c[3][:34]} " \
           f"({c[0] - PS.BX0:.2f}, {PS.BY0 + PS.H - c[1]:.2f}), {math.hypot(a[0] - c[0], a[1] - c[1]):.2f} mm"
    ni = NN.find(b, net)
    inner = pcbnew.SHAPE_POLY_SET()
    for i in main_g:
        for l, ps in items[i][1].items():
            if l not in outer and items[i][0].startswith("Zone"):
                inner.BooleanAdd(ps)
    pads = any(items[i][0].startswith("Pad") for i in g)
    v = None
    if direct(b, net, a, c, ni):
        ok.append(what + " (straight track)")
    elif (v := overlap_via(b, net, items, g, main_g, ni)):
        ok.append(f"{net}: via where the two groups' copper overlaps on two layers, at ({v[0] - PS.BX0:.2f}, "
                  f"{PS.BY0 + PS.H - v[1]:.2f})")
    elif inner.OutlineCount() and outer_g and (v := stub_via(b, net, outer_g, inner, ni)):
        ok.append(what + f" (stub and via into its inner-layer fill at ({v[0] - PS.BX0:.2f}, "
                         f"{PS.BY0 + PS.H - v[1]:.2f}))")
    elif (v := bridge(b, net, items, g, main_g, a, c, ni, outer)):
        ok.append(what + f" (bridge: {v})")
    elif pads and PJ.join(b, net, (a[0], a[1], a[3]), (c[0], c[1], c[3]), keep):
        ok.append(what + " (A*)")
    elif pads and (r := open_retry(b, net, src, dst, keep)):
        ok.append(f"{net}: {r[0][3][:34]} ({r[0][0] - PS.BX0:.2f}, {PS.BY0 + PS.H - r[0][1]:.2f}) -> {r[1][3][:34]} "
                  f"({r[1][0] - PS.BX0:.2f}, {PS.BY0 + PS.H - r[1][1]:.2f}), {r[2]:.2f} mm (A* from open copper, "
                  f"{OPEN_PAD:.0f} mm window)")
    else:
        tried[id(g)] = what
        return False
    return True


def nearest(src, dst):
    """(a, c, distance): the nearest pair of candidate ends, a in src and c in dst (a change of outer layer costs
    LAYER_JUMP), or None when either list is empty."""
    if not src or not dst:
        return None
    A = np.array([(p[0], p[1], p[2]) for p in src], np.float64)
    B = np.array([(p[0], p[1], p[2]) for p in dst], np.float64)
    best = (math.inf, 0, 0)
    for k0 in range(0, len(A), 64):          # chunked: a big group has tens of thousands of outline points
        a_ = A[k0:k0 + 64]
        D = np.hypot(a_[:, None, 0] - B[None, :, 0], a_[:, None, 1] - B[None, :, 1]) + \
            LAYER_JUMP * (a_[:, None, 2] != B[None, :, 2])
        i, j = np.unravel_index(np.argmin(D), D.shape)
        if D[i, j] < best[0]:
            best = (D[i, j], k0 + i, j)
    return src[best[1]], dst[best[2]], best[0]


def window(a, c, pad):
    PJ.G = PJ.Grid(min(a[0], c[0]) - pad, min(a[1], c[1]) - pad, max(a[0], c[0]) + pad, max(a[1], c[1]) + pad)


def open_retry(b, net, src, dst, keep):
    """The A* from the two groups' nearest points failed: retry from open copper, the nearest track or via point of
    each group for each pair of outer layers (nearest pair first, OPEN_TRIES at most), in an OPEN_PAD window. The
    nearest points are often pads in a fine-pitch row whose neighbours' clearances wall them in, and the 4 mm window
    may hold no way round (cs_probe 2026-11-14: QW_3V3's two halves, the Qwiic port and the Lepton socket, 55 mm
    apart: U33.5 to U26.5 was blocked at once, while an L8 track end of each half joined in 1 s, the way east of the
    new USB-C IN cut-off's L8 wiring, under J3 and J4). (a, c, distance) of the pair joined, or None."""
    so = [p for p in src if p[3].startswith(("Track", "Via"))]
    do = [p for p in dst if p[3].startswith(("Track", "Via"))]
    pairs = []
    for la in {p[2] for p in so}:
        for lc in {p[2] for p in do}:
            r = nearest([p for p in so if p[2] == la], [p for p in do if p[2] == lc])
            if r:
                pairs.append(r)
    pad0 = PJ.PAD                            # join() builds its grid with power_join's PAD round the two ends
    PJ.PAD = OPEN_PAD
    try:
        for a, c, d in sorted(pairs, key=lambda r: r[2])[:OPEN_TRIES]:
            if PJ.join(b, net, (a[0], a[1], a[3]), (c[0], c[1], c[3]), keep):
                return a, c, math.hypot(a[0] - c[0], a[1] - c[1])
    finally:
        PJ.PAD = pad0
    return None


if __name__ == "__main__":
    main()
