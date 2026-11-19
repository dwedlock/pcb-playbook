"""Necks in one net's copper on one layer, found the way KiCad's connection_width DRC finds them: a Python copy of its
POLYGON_TEST (pcbnew/drc/drc_test_provider_connection_width.cpp, KiCad 10) on the union of the net's zone fills,
tracks, vias and pads on that layer. kicad-cli's DRC report lists a warning's items only, and a zone's position there
is its outline's first corner, not the neck (cs_probe gate B run 19, 2026-11-05: the warning read (196.3, 27.7), the
L1 GND pour's anchor; the neck was 0.095 mm at (45.25, 45.00), between C125.2's thermal relief corner and an
MADC_AIN0 via's clearance). This finds where the neck is, so a fix can go there.

KiCad's test: at each reflex corner of a copper outline (holes included), the nearest corner closer than the minimum
width less a margin (2 x (0.5 um DRC epsilon + the board's max error + 0.5 um fill margin): 0.115 mm for 0.127 at
0.005 max error) that is not its neighbour along the outline nor the same point, such that the cut between them runs
inside the copper and, on both sides of the cut, the outline swings out further than that width in both x and y (or
runs round a whole ring first). Each such pair is one warning, its marker at the pair's midpoint, "actual" its length.
KiCad walks a fractured outline but skips the fracture bridges as it walks, so this walks each ring (outline or hole)
on its own; the bridges' own corners are not modelled, so match a DRC warning by its actual width (for_violations).

    find(board, net, layer, min_w_mm, max_err_mm) -> [(width_mm, (mx, my), (ax, ay), (bx, by))]   KiCad mm, narrowest first
    for_violations(board, board_path, drc_violations) -> [(violation, net, layer, neck)]: the necks DRC reported
    PCB_PROJECT=<board dir> python run.py necks <board.kicad_pcb> <net> <layer name> [min_w]   (KiCad's python)
"""
import json
import math
import os
import re
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

ARC_ERR = 0.005                    # mm: KiCad's ARC_HIGH_DEF, the DRC's arc approximation


def MM(x):
    """mm to KiCad's internal nm, rounded as pcbnew.FromMM does (no pcbnew needed: test_necks.py runs without it)."""
    return int(round(x * 1e6))


def TO(n):
    return n / 1e6


def _rule(path, key, default):
    try:
        j = json.load(open(os.path.splitext(path)[0] + ".kicad_pro", encoding="utf-8"))
        return float(j["board"]["design_settings"]["rules"].get(key, default))
    except (OSError, ValueError, KeyError, TypeError):
        return default


def min_connection(path):
    """The board's minimum connection width in mm, read from the .kicad_pro beside it (a board loaded by pcbnew's
    python leaves the project's design settings unread)."""
    return _rule(path, "min_connection", 0.0)


def max_error(path):
    """The board's max error (arc approximation) in mm, from the .kicad_pro; KiCad's default 0.005 when unset."""
    return _rule(path, "max_error", 0.005)


def _bare(n):
    import netnames as NN
    return NN.bare(n)


def copper(b, net, layer):
    """The net's copper on the layer as one SHAPE_POLY_SET union: zone fills, tracks, vias and pads (the DRC's items)."""
    import pcbnew
    u = pcbnew.SHAPE_POLY_SET()
    err = MM(ARC_ERR)
    for z in b.Zones():
        if not z.GetIsRuleArea() and _bare(z.GetNetname()) == net and z.IsOnLayer(layer):
            z.TransformShapeToPolygon(u, layer, 0, err, pcbnew.ERROR_OUTSIDE)
    for t in b.GetTracks():
        if _bare(t.GetNetname()) != net:
            continue
        if (t.GetClass() == "PCB_VIA" and t.IsOnLayer(layer)) or (t.GetClass() != "PCB_VIA" and t.GetLayer() == layer):
            t.TransformShapeToPolygon(u, layer, 0, err, pcbnew.ERROR_OUTSIDE)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if _bare(p.GetNetname()) == net and p.IsOnLayer(layer):
                p.TransformShapeToPolygon(u, layer, 0, err, pcbnew.ERROR_OUTSIDE)
    u.Simplify()
    return u


def _area(p, q, r):
    return (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])


def _ring(pts):
    """[(x, y, i)] of one ring as KiCad's createList keeps it: a point equal to the one before it is dropped (and a last
    point equal to the first), each keeping its index along the chain."""
    out = []
    for i, q in enumerate(pts):
        if not out or (q[0], q[1]) != (out[-1][0], out[-1][1]):
            out.append((q[0], q[1], i))
    if len(out) > 1 and out[-1][:2] == out[0][:2]:
        out.pop()
    return out


def _outline_pairs(rings, L):
    """KiCad's FindPairs on one outline (rings[0]) and its holes, coordinates in nm; returns [(a, b)] vertex pairs."""
    o = rings[0]
    s = sum((o[(i + 1) % len(o)][0] - o[i][0]) * (o[(i + 1) % len(o)][1] + o[i][1]) for i in range(len(o)))
    if s > 0:                                        # KiCad's createList winding: reverse so the sum is not positive
        rings = [r[::-1] for r in rings]
    rings = [r for r in (_ring(r) for r in rings) if len(r) > 2]
    if not rings:
        return []
    total = sum(len(r) for r in rings)
    grid = {}
    for ri, r in enumerate(rings):
        for k, (x, y, _i) in enumerate(r):
            grid.setdefault((x // L, y // L), []).append((ri, k))

    def nxt(v):
        return (v[0], (v[1] + 1) % len(rings[v[0]]))

    def prv(v):
        return (v[0], (v[1] - 1) % len(rings[v[0]]))

    def P(v):
        return rings[v[0]][v[1]][:2]

    def I(v):
        return rings[v[0]][v[1]][2]

    def locally_inside(a, b):
        A, B, AN, AP = P(a), P(b), P(nxt(a)), P(prv(a))
        if _area(AP, A, AN) < 0:
            return _area(A, B, AN) >= 0 and _area(A, AP, B) >= 0
        return _area(A, B, AP) < 0 or _area(A, AN, B) < 0

    def substantial(a, b):
        """KiCad 10's isSubstantial: each way round from a, the outline swings out more than L in x and y before it
        reaches b, or it comes back to a (b is on another ring)."""
        A, B = P(a), P(b)
        for step in (nxt, prv):
            xc = yc = False
            v, checked = step(a), 0
            while P(v) != B and P(v) != A and checked < total and not (xc and yc):
                q = P(v)
                xc |= abs(q[0] - A[0]) > L
                yc |= abs(q[1] - A[1]) > L
                v, checked = step(v), checked + 1
            if P(v) != A and not (xc and yc):
                return False
        return True

    def kink(a):
        if locally_inside(prv(a), nxt(a)):          # a convex corner: no neck starts here
            return None
        A = P(a)
        best, bd = None, None
        gx, gy = A[0] // L, A[1] // L
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for v in grid.get((gx + dx, gy + dy), ()):
                    q = P(v)
                    d2 = (q[0] - A[0]) ** 2 + (q[1] - A[1]) ** 2
                    if not 0 < d2 < L * L or (v[0] == a[0] and abs(I(v) - I(a)) <= 1) or (bd is not None and d2 >= bd):
                        continue
                    if locally_inside(v, a) and substantial(v, a) and substantial(a, v):
                        best, bd = v, d2
        return best

    hits, pairs, out = set(), set(), []
    for ri, r in enumerate(rings):
        for k in range(len(r)):
            a = (ri, k)
            if a in hits:
                continue
            m = kink(a)
            if m is None or m in hits:
                continue
            key = tuple(sorted((a, m)))
            if key in pairs:
                continue
            pairs.add(key)
            hits.update([a, m, nxt(a), prv(a), nxt(m), prv(m)])
            out.append((P(a), P(m)))
    return out


def find(b, net, layer, min_w, max_err=0.005):
    """Every neck KiCad's connection_width test finds in the net's copper on the layer for minimum width min_w (mm; the
    board's max error max_err), narrowest first: (width, midpoint, end a, end b), KiCad mm."""
    L = MM(min_w) - 2 * (MM(0.0005) + MM(max_err) + MM(0.0005))
    if L <= 0:
        return []
    u = copper(b, _bare(net), layer)
    out = []
    for oi in range(u.OutlineCount()):
        chains = [u.Outline(oi)] + [u.Hole(oi, h) for h in range(u.HoleCount(oi))]
        out += pairs_mm([[(c.CPoint(k).x, c.CPoint(k).y) for k in range(c.PointCount())] for c in chains], L)
    return sorted(out)


def pairs_mm(rings, L):
    """_outline_pairs as (width, midpoint, end a, end b) in mm, for rings in nm (rings[0] the outline, then its holes)."""
    return [(TO(int(round(math.hypot(A[0] - B[0], A[1] - B[1])))), (TO((A[0] + B[0]) // 2), TO((A[1] + B[1]) // 2)),
             (TO(A[0]), TO(A[1])), (TO(B[0]), TO(B[1]))) for A, B in _outline_pairs(rings, L)]


def for_violations(b, path, viols):
    """[(violation, net, layer, neck)] for each kicad-cli DRC connection_width violation (its JSON dict) whose neck this
    finds: the violation's nets (its items) and layer (the description's end), at its minimum width, a neck of the
    reported actual width (to 0.0001 mm, as DRC prints it)."""
    out, cache, err = [], {}, max_error(path)
    for v in viols:
        if v.get("type") != "connection_width":
            continue
        d = v.get("description", "")
        m = re.search(r"\(([^()]*)\)\s*$", d)
        w = re.search(r"minimum connection width ([0-9.]+) mm", d)
        act = re.search(r"actual ([0-9.]+) mm", d)
        lay = b.GetLayerID(m.group(1)) if m else -1
        if lay < 0 or not w or not act:
            continue
        nets = {_bare(n.group(1)) for it in v.get("items", []) for n in [re.search(r"\[([^\]]*)\]", it.get("description", ""))] if n}
        for net in sorted(nets):
            key = (net, lay, w.group(1))
            if key not in cache:
                cache[key] = find(b, net, lay, float(w.group(1)), err)
            out += [(v, net, lay, n) for n in cache[key] if abs(n[0] - float(act.group(1))) < 0.00015]
    return out


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    from kio import load_board
    path, net, lname = argv[0], argv[1], argv[2]
    b = load_board(path)
    lay = b.GetLayerID(lname)
    if lay < 0:
        raise SystemExit(f"necks: no layer {lname!r}")
    w = float(argv[3]) if len(argv) > 3 else min_connection(path)
    res = find(b, net, lay, w, max_error(path))
    print(f"necks: {len(res)} in {net} on {lname} under {w} mm")
    for d, mid, a, c in res:
        print(f"  {d:.4f} mm at ({mid[0]:.3f}, {mid[1]:.3f})  ends ({a[0]:.3f}, {a[1]:.3f}) ({c[0]:.3f}, {c[1]:.3f})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
