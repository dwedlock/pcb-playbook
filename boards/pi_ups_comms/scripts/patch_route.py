"""Tiny obstacle-aware router (F.Cu + one inner layer) for the odd connection Freerouting leaves open (no 12-minute re-route needed).

    connect_pad(b, ref, pad, width=0.2)   join a pad to the nearest copper of its own net (track end, pad, via) on F.Cu

Grid search (0.1 mm, 8 directions) with layer changes through 0.55/0.3 vias. Other-net copper is dilated by half the new track width + clearance
(vias by the via radius). Zone fills are ignored on purpose: the refill afterwards clears around the new copper.
"""
import heapq
import math

import numpy as np
import pcbnew

TO, MM = pcbnew.ToMM, pcbnew.FromMM
STEP = 0.1
CLR = 0.19
VIA_D, VIA_DRILL = 0.55, 0.3
LAYERS = (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu)      # F.Cu, L3, L4 (L2/L5/L6 are GND planes)
VIA_LAYERS = (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu)     # layers a through via touches (In1/In4/B are GND planes)
VIA_COST = 4.0


def _collect(b, net):
    """other-net copper per layer: rects (pads), segments (tracks), discs (vias, all layers)."""
    per = {l: dict(rects=[], segs=[]) for l in VIA_LAYERS}
    discs = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() == net:
                continue
            bb = p.GetBoundingBox()
            r = (TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom()))
            for l in VIA_LAYERS:
                if p.IsOnLayer(l):
                    per[l]["rects"].append(r)
    for t in b.GetTracks():
        if t.GetNetname() == net:
            continue
        if t.GetClass() == "PCB_VIA":
            discs.append((TO(t.GetPosition().x), TO(t.GetPosition().y), TO(t.GetWidth(pcbnew.F_Cu)) / 2))
        elif t.GetLayer() in per:
            per[t.GetLayer()]["segs"].append((TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2))
    return per, discs


def _own(b, net, exclude_key):
    pts = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() == net and p.IsOnLayer(pcbnew.F_Cu) and (fp.GetReference(), p.GetNumber()) != exclude_key:
                bb = p.GetBoundingBox()
                pts.append(("rect", TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())))
    for t in b.GetTracks():
        if t.GetNetname() != net:
            continue
        if t.GetClass() == "PCB_VIA":
            pts.append(("disc", TO(t.GetPosition().x), TO(t.GetPosition().y), TO(t.GetWidth(pcbnew.F_Cu)) / 2))
        elif t.GetLayer() == pcbnew.F_Cu:
            pts.append(("seg", TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2))
    return pts


def _mask(X, Y, rects, segs, discs, need):
    m = np.zeros(X.shape, dtype=bool)
    for (l, t, r, bt) in rects:
        dx = np.maximum(np.maximum(l - X, X - r), 0)
        dy = np.maximum(np.maximum(t - Y, Y - bt), 0)
        m |= np.hypot(dx, dy) < need
    for (ax, ay, bx, by, w) in segs:
        dxs, dys = bx - ax, by - ay
        L = dxs * dxs + dys * dys
        tt = np.zeros_like(X) if L == 0 else np.clip(((X - ax) * dxs + (Y - ay) * dys) / L, 0, 1)
        m |= np.hypot(X - ax - tt * dxs, Y - ay - tt * dys) < need + w
    for (cx, cy, rr) in discs:
        m |= np.hypot(X - cx, Y - cy) < need + rr
    return m


def _simplify(pts):
    if len(pts) < 3:
        return pts
    keep = [pts[0]]
    for a, m, c in zip(pts, pts[1:], pts[2:]):
        if abs((m[0] - a[0]) * (c[1] - m[1]) - (m[1] - a[1]) * (c[0] - m[0])) > 1e-6:
            keep.append(m)
    keep.append(pts[-1])
    return keep


def connect_pad(b, ref, pad, width=0.2, margin=14.0, targets=None):
    fp = next(f for f in b.GetFootprints() if f.GetReference() == ref)
    p = next(q for q in fp.Pads() if q.GetNumber() == pad)
    net = p.GetNetname()
    sx, sy = TO(p.GetPosition().x), TO(p.GetPosition().y)
    if targets is None:
        targets = _own(b, net, (ref, pad))
    if not targets:
        print(f"patch_route: no own-net copper to join for {ref}.{pad} [{net}]")
        return False
    x0, y0 = sx - margin, sy - margin
    nx = ny = int(2 * margin / STEP) + 1
    xs, ys = x0 + np.arange(nx) * STEP, y0 + np.arange(ny) * STEP
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    per, discs = _collect(b, net)
    need_t = width / 2 + CLR
    need_v = VIA_D / 2 + CLR
    blocked_t = [_mask(X, Y, per[l]["rects"], per[l]["segs"], discs, need_t) for l in LAYERS]
    blocked_v = _mask(X, Y, sum((per[l]["rects"] for l in VIA_LAYERS), []), sum((per[l]["segs"] for l in VIA_LAYERS), []), discs, need_v)
    blocked_v |= _mask(X, Y, [], [], _all_vias(b), VIA_DRILL / 2 + 0.3)
    holes = _npth_holes(b)
    blocked_v |= _mask(X, Y, [], [], holes, VIA_D / 2 + 0.3)
    blocked_v |= _mask(X, Y, _smd_pads(b, net), [], [], VIA_D / 2 + 0.05)
    blocked_t = [m | _mask(X, Y, [], [], holes, width / 2 + 0.3) for m in blocked_t]
    goal = np.zeros((nx, ny), dtype=bool)
    for tg in targets:
        if tg[0] == "rect":
            _, l, t, r, bt = tg
            dx = np.maximum(np.maximum(l - X, X - r), 0)
            dy = np.maximum(np.maximum(t - Y, Y - bt), 0)
            goal |= np.hypot(dx, dy) < width / 2 + 0.02
        elif tg[0] == "disc":
            goal |= np.hypot(X - tg[1], Y - tg[2]) < tg[3] + width / 2 + 0.02
        else:
            _, ax, ay, bx, by, w = tg
            dxs, dys = bx - ax, by - ay
            L = dxs * dxs + dys * dys
            tt = np.zeros_like(X) if L == 0 else np.clip(((X - ax) * dxs + (Y - ay) * dys) / L, 0, 1)
            goal |= np.hypot(X - ax - tt * dxs, Y - ay - tt * dys) < w + width / 2 + 0.02
    pb = p.GetBoundingBox()
    inpad = (X >= TO(pb.GetLeft())) & (X <= TO(pb.GetRight())) & (Y >= TO(pb.GetTop())) & (Y <= TO(pb.GetBottom()))
    blocked_t[0] &= ~goal
    blocked_t[0] &= ~inpad
    start = (0, int(round((sx - x0) / STEP)), int(round((sy - y0) / STEP)))
    moves = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
    heap = [(0.0, start)]
    came, cost = {}, {start: 0.0}
    end = None
    while heap:
        f, c = heapq.heappop(heap)
        if f > cost.get(c, 1e18):
            continue
        k, i, j = c
        if k == 0 and goal[i, j] and (i, j) != start[1:] and not inpad[i, j]:
            end = c
            break
        nbrs = []
        for dx, dy, w in moves:
            n = (k, i + dx, j + dy)
            if not (0 <= n[1] < nx and 0 <= n[2] < ny) or blocked_t[k][n[1], n[2]]:
                continue
            if abs(dx) + abs(dy) == 2 and (blocked_t[k][i + dx, j] or blocked_t[k][i, j + dy]):
                continue
            nbrs.append((n, w))
        if not blocked_v[i, j] and not inpad[i, j]:      # layer change: room for a through via here + a free track cell on the new layer
            for k2 in range(len(LAYERS)):
                if k2 != k and not blocked_t[k2][i, j]:
                    nbrs.append(((k2, i, j), VIA_COST))
        for n, w in nbrs:
            g = cost[c] + w
            if g < cost.get(n, 1e18):
                cost[n] = g
                came[n] = c
                heapq.heappush(heap, (g, n))
    if end is None:
        print(f"patch_route: NO PATH for {ref}.{pad} [{net}] within {margin} mm (blocked F {int(blocked_t[0].sum())}, goal {int(goal.sum())})")
        return False
    path = [end]
    while path[-1] != start:
        path.append(came[path[-1]])
    path.reverse()
    ni = b.FindNet(net)

    def xy(c):
        return (x0 + c[1] * STEP, y0 + c[2] * STEP)

    def add_run(run):
        nonlocal segs_made, length
        pts = _simplify([xy(c) for c in run])
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
            t.SetWidth(MM(width)); t.SetNet(ni); t.SetLayer(LAYERS[run[0][0]])
            b.Add(t)
            segs_made += 1
            length += math.hypot(c[0] - a[0], c[1] - a[1])
    # snap: extend the last cell to the closest point of the own-net copper it reached
    ex, ey = xy(path[-1])
    best = None
    for tg in targets:
        if tg[0] == "rect":
            cx, cy = min(max(ex, tg[1]), tg[3]), min(max(ey, tg[2]), tg[4])
        elif tg[0] == "disc":
            cx, cy = tg[1], tg[2]
        else:
            _, ax, ay, bx, by, w = tg
            dxs, dys = bx - ax, by - ay
            L = dxs * dxs + dys * dys
            tt = 0 if L == 0 else max(0, min(1, ((ex - ax) * dxs + (ey - ay) * dys) / L))
            cx, cy = ax + tt * dxs, ay + tt * dys
        d = math.hypot(ex - cx, ey - cy)
        if best is None or d < best[0]:
            best = (d, cx, cy)
    snap = best if best and 0.0005 < best[0] < 0.6 else None
    segs_made = vias_made = 0
    length = 0.0
    run = [path[0]]
    for prev, cur in zip(path, path[1:]):
        if cur[0] != prev[0]:
            add_run(run)
            v = pcbnew.PCB_VIA(b)
            vx, vy = xy(cur)
            v.SetPosition(pcbnew.VECTOR2I(MM(vx), MM(vy)))
            v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(ni)
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            b.Add(v)
            vias_made += 1
            run = [cur]
        else:
            run.append(cur)
    add_run(run)
    if snap:
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(MM(ex), MM(ey))); t.SetEnd(pcbnew.VECTOR2I(MM(snap[1]), MM(snap[2])))
        t.SetWidth(MM(width)); t.SetNet(ni); t.SetLayer(LAYERS[0])
        b.Add(t)
        segs_made += 1
        length += snap[0]
    print(f"patch_route: {ref}.{pad} [{net}] joined with {segs_made} segments, {vias_made} vias, {length:.1f} mm")
    return True


# ---------------------------------------------------------------- open-net repair (clusters of same-net copper)
def _rect_seg_dist(rect, ax, ay, bx, by):
    l, t, r, bt = rect
    inside = lambda x, y: l <= x <= r and t <= y <= bt
    if inside(ax, ay) or inside(bx, by):
        return 0.0
    edges = [(l, t, r, t), (r, t, r, bt), (r, bt, l, bt), (l, bt, l, t)]
    return min(_seg_seg_dist(ax, ay, bx, by, *e) for e in edges)


def _seg_seg_dist(ax, ay, bx, by, cx, cy, dx, dy):
    def cross(ox, oy, px, py, qx, qy):
        return (px - ox) * (qy - oy) - (py - oy) * (qx - ox)
    d1, d2 = cross(ax, ay, bx, by, cx, cy), cross(ax, ay, bx, by, dx, dy)
    d3, d4 = cross(cx, cy, dx, dy, ax, ay), cross(cx, cy, dx, dy, bx, by)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(_seg_d(ax, ay, cx, cy, dx, dy), _seg_d(bx, by, cx, cy, dx, dy), _seg_d(cx, cy, ax, ay, bx, by), _seg_d(dx, dy, ax, ay, bx, by))


def _seg_d(px, py, ax, ay, bx, by):
    dxs, dys = bx - ax, by - ay
    L = dxs * dxs + dys * dys
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dxs + (py - ay) * dys) / L))
    return math.hypot(px - ax - t * dxs, py - ay - t * dys)


def _net_items(b, net):
    items = []                 # (kind, layers, prim, ref_pad)
    thru = (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() != net:
                continue
            bb = p.GetBoundingBox()
            rect = (TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom()))
            layers = set(VIA_LAYERS) if p.GetAttribute() in thru else {l for l in VIA_LAYERS if p.IsOnLayer(l)} | ({pcbnew.F_Cu} if p.IsOnLayer(pcbnew.F_Cu) else set())
            shape = p.GetShape(pcbnew.F_Cu) if p.IsOnLayer(pcbnew.F_Cu) else p.GetShape(pcbnew.B_Cu)
            if shape in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL):
                # round pads as capsules: a join that ends in the corner of a round pad's bounding box misses the copper
                # (header pin 13, run 17)
                (l, t, r, bt), w, h = rect, rect[2] - rect[0], rect[3] - rect[1]
                cx, cy, rr = (l + r) / 2, (t + bt) / 2, min(w, h) / 2
                ext = (max(w, h) - min(w, h)) / 2
                prim = (cx - ext, cy, cx + ext, cy, rr) if w >= h else (cx, cy - ext, cx, cy + ext, rr)
                items.append(("cap", layers, prim, (fp.GetReference(), p.GetNumber())))
                continue
            items.append(("rect", layers, rect, (fp.GetReference(), p.GetNumber())))
    for t in b.GetTracks():
        if t.GetNetname() != net:
            continue
        if t.GetClass() == "PCB_VIA":
            x, y, r = TO(t.GetPosition().x), TO(t.GetPosition().y), TO(t.GetWidth(pcbnew.F_Cu)) / 2
            items.append(("cap", set(VIA_LAYERS), (x, y, x, y, r), None))
        else:
            items.append(("cap", {t.GetLayer()}, (TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2), None))
    return items


def _touching(a, b, tol=0.02):
    if not (a[1] & b[1]):
        return False
    if a[0] == "rect" and b[0] == "rect":
        (l1, t1, r1, b1), (l2, t2, r2, b2) = a[2], b[2]
        return l1 - tol <= r2 and l2 - tol <= r1 and t1 - tol <= b2 and t2 - tol <= b1
    if a[0] == "rect":
        a, b = b, a
    if b[0] == "rect":
        ax, ay, bx, by, r = a[2]
        return _rect_seg_dist(b[2], ax, ay, bx, by) - r <= tol
    ax, ay, bx, by, r1 = a[2]
    cx, cy, dx, dy, r2 = b[2]
    return _seg_seg_dist(ax, ay, bx, by, cx, cy, dx, dy) - r1 - r2 <= tol


def _all_vias(b):
    return [(TO(t.GetPosition().x), TO(t.GetPosition().y), VIA_DRILL / 2) for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]


def _smd_pads(b, net):
    """Bounding boxes of the net's own SMD pads: a via there is a via-in-pad (solder drains into the open barrel). Other nets'
    pads are already obstacles in _collect."""
    return [(TO(p.GetBoundingBox().GetLeft()), TO(p.GetBoundingBox().GetTop()), TO(p.GetBoundingBox().GetRight()), TO(p.GetBoundingBox().GetBottom()))
            for fp in b.GetFootprints() for p in fp.Pads()
            if p.GetNetname() == net and p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)]


def _npth_holes(b):
    """Bare (non-plated) holes, e.g. J5's Tag-Connect locating holes: no copper, so _collect never sees them."""
    return [(TO(p.GetPosition().x), TO(p.GetPosition().y), TO(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2)
            for fp in b.GetFootprints() for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH]


def open_clusters(b, net):
    """Clusters of the net's pads/tracks/vias as the DRC sees them: direct copper contact, plus every item touching the same
    FILL ISLAND of a zone (a zone split into several islands is several nodes, which is where 'unconnected' pour errors come from)."""
    items = _net_items(b, net)
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        parent[find(i)] = find(j)
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if _touching(items[i], items[j]):
                union(i, j)
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != net:
            continue
        for layer in [z.GetLayer()]:
            ps = z.GetFilledPolysList(layer)
            for k in range(ps.OutlineCount()):
                members = []
                for i, (kind, layers, prim, ref) in enumerate(items):
                    if layer not in layers and not (kind == "cap" and prim[0] == prim[2] and prim[1] == prim[3] and ref is None):
                        continue                  # (a via reaches every layer; a round SMD pad such as a test point does not)
                    pts = ([((prim[0] + prim[2]) / 2, (prim[1] + prim[3]) / 2)] if kind == "rect"
                           else [(prim[0], prim[1]), (prim[2], prim[3]), ((prim[0] + prim[2]) / 2, (prim[1] + prim[3]) / 2)])
                    if any(ps.Contains(pcbnew.VECTOR2I(MM(x), MM(y)), k) for x, y in pts):
                        members.append(i)
                for m in members[1:]:
                    union(m, members[0])
    groups = {}
    for i in range(len(items)):
        groups.setdefault(find(i), []).append(i)
    return items, list(groups.values())


def _net_objects(b, net):
    """Same order as _net_items: pads, then tracks/vias."""
    objs = [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname() == net]
    objs += [t for t in b.GetTracks() if t.GetNetname() == net]
    return objs


def _open_clusters_geometric(b, net):
    items = _net_items(b, net)
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if _touching(items[i], items[j]):
                parent[find(i)] = find(j)
    groups = {}
    for i in range(len(items)):
        groups.setdefault(find(i), []).append(i)
    return items, list(groups.values())


def repair_open_nets(b, skip=(), width=0.2):
    """Join copper clusters of every net not listed in `skip` (nets carried by zones: GND, pours). Returns the number of joins made."""
    made = 0
    seen = set()
    for t in b.GetTracks():
        seen.add(t.GetNetname())
    for fp in b.GetFootprints():
        for p in fp.Pads():
            seen.add(p.GetNetname())
    for net in sorted(n for n in seen if n and n not in skip and not n.startswith("unconnected-")):
        items, groups = open_clusters(b, net)
        if len(groups) < 2:
            continue
        groups.sort(key=len)
        small = groups[0]
        pad_items = [items[i][3] for i in small if items[i][3]]
        if not pad_items:
            continue
        others = [items[i] for g in groups[1:] for i in g]
        tg = []
        for kind, layers, prim, _ in others:
            if pcbnew.F_Cu not in layers:
                continue
            if kind == "rect":
                tg.append(("rect",) + tuple(prim))
            elif prim[0] == prim[2] and prim[1] == prim[3]:
                tg.append(("disc", prim[0], prim[1], prim[4]))
            else:
                tg.append(("seg",) + tuple(prim))
        ref, pad = pad_items[0]
        print(f"repair: net {net} has {len(groups)} clusters; joining {ref}.{pad}")
        if connect_pad(b, ref, pad, width=width, targets=tg):
            made += 1
    return made


# ---------------------------------------------------------------- cluster-to-cluster joining, driven by the DRC's unconnected list
def _rasterize(items, X, Y, width_extra=0.0, layer=pcbnew.F_Cu):
    """boolean mask of the given _net_items entries' copper on one layer (vias and THT pads are on every layer)."""
    m = np.zeros(X.shape, dtype=bool)
    for kind, layers, prim, _ in items:
        if layer not in layers:
            continue
        if kind == "rect":
            l, t, r, bt = prim
            m |= (X >= l - width_extra) & (X <= r + width_extra) & (Y >= t - width_extra) & (Y <= bt + width_extra)
        else:
            ax, ay, bx, by, rr = prim
            dxs, dys = bx - ax, by - ay
            L = dxs * dxs + dys * dys
            tt = np.zeros_like(X) if L == 0 else np.clip(((X - ax) * dxs + (Y - ay) * dys) / L, 0, 1)
            m |= np.hypot(X - ax - tt * dxs, Y - ay - tt * dys) <= rr + width_extra
    return m


def join_clusters(b, net, items_a, items_b, width=0.2, pad_margin=4.0):
    """Route from any copper of cluster A to any copper of cluster B (F.Cu / L3 / L4, through vias). Returns True when tracks were added."""
    allp = [it[2] for it in items_a + items_b]
    xs_all = [v for p in allp for v in ((p[0], p[2]) if len(p) == 4 else (p[0], p[2]))]
    ys_all = [v for p in allp for v in ((p[1], p[3]) if len(p) == 4 else (p[1], p[3]))]
    x0, x1 = min(xs_all) - pad_margin, max(xs_all) + pad_margin
    y0, y1 = min(ys_all) - pad_margin, max(ys_all) + pad_margin
    nx, ny = int((x1 - x0) / STEP) + 1, int((y1 - y0) / STEP) + 1
    if nx * ny > 6_000_000:
        print(f"join: window too large for {net}")
        return False
    xs, ys = x0 + np.arange(nx) * STEP, y0 + np.arange(ny) * STEP
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    per, discs = _collect(b, net)
    need_t, need_v = width / 2 + CLR, VIA_D / 2 + CLR
    blocked_t = [_mask(X, Y, per[l]["rects"], per[l]["segs"], discs, need_t) for l in LAYERS]
    blocked_v = _mask(X, Y, sum((per[l]["rects"] for l in VIA_LAYERS), []), sum((per[l]["segs"] for l in VIA_LAYERS), []), discs, need_v)
    blocked_v |= _mask(X, Y, [], [], _all_vias(b), VIA_DRILL / 2 + 0.3)      # hole-to-hole 0.25 mm to every via, any net
    holes = _npth_holes(b)                                                      # copper-to-hole 0.25 mm (+0.05) to bare holes
    blocked_v |= _mask(X, Y, [], [], holes, VIA_D / 2 + 0.3)
    blocked_v |= _mask(X, Y, _smd_pads(b, net), [], [], VIA_D / 2 + 0.05)      # no via in the net's own SMD pads (round-3 review PC-6)
    blocked_t = [m | _mask(X, Y, [], [], holes, width / 2 + 0.3) for m in blocked_t]
    # start and goal on every routing layer: a cluster's vias and inner tracks count too (a pre-routed escape via whose F.Cu side
    # is boxed in can still be reached on L3/L4)
    starts = [_rasterize(items_a, X, Y, 0.0, l) for l in LAYERS]
    goals = [_rasterize(items_b, X, Y, 0.02, l) for l in LAYERS]
    goal = np.logical_or.reduce(goals)
    if not any(m.any() for m in starts) or not goal.any():
        print(f"join: no copper to start/end on for {net} (start {int(sum(m.sum() for m in starts))}, goal {int(goal.sum())})")
        return False
    moves = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
    heap, came, cost = [], {}, {}
    gi, gj = np.nonzero(goal)
    gcx, gcy = float(gi.mean()), float(gj.mean())
    grad = float(max(gi.max() - gi.min(), gj.max() - gj.min())) / 2
    hfun = lambda i, j: max(0.0, math.hypot(i - gcx, j - gcy) - grad)      # cells; weighted 1.0 (mildly inadmissible: goal is a blob)
    for k0, st in enumerate(starts):
        for i, j in zip(*np.nonzero(st)):
            c = (k0, int(i), int(j))
            cost[c] = 0.0
            heap.append((hfun(i, j), c))
    heapq.heapify(heap)
    end = None
    expansions = 0
    while heap:
        f, c = heapq.heappop(heap)
        k, i, j = c
        if f - hfun(i, j) > cost.get(c, 1e18) + 1e-9:
            continue
        expansions += 1
        if expansions > 400_000:
            break
        if goals[k][i, j]:
            end = c
            break
        for dx, dy, w in moves:
            n = (k, i + dx, j + dy)
            if not (0 <= n[1] < nx and 0 <= n[2] < ny) or (blocked_t[k][n[1], n[2]] and not (goals[k][n[1], n[2]] or starts[k][n[1], n[2]])):
                continue
            if abs(dx) + abs(dy) == 2 and (blocked_t[k][i + dx, j] or blocked_t[k][i, j + dy]):
                continue
            g = cost[c] + w
            if g < cost.get(n, 1e18):
                cost[n] = g; came[n] = c; heapq.heappush(heap, (g + hfun(n[1], n[2]), n))
        if not blocked_v[i, j]:
            for k2 in range(len(LAYERS)):
                if k2 != k and not blocked_t[k2][i, j]:
                    n = (k2, i, j)
                    g = cost[c] + VIA_COST
                    if g < cost.get(n, 1e18):
                        cost[n] = g; came[n] = c; heapq.heappush(heap, (g + hfun(n[1], n[2]), n))
    if end is None:
        print(f"join: NO PATH for {net} ({expansions} expansions)")
        return False
    path = [end]
    while path[-1] in came:
        path.append(came[path[-1]])
    path.reverse()
    ni = b.FindNet(net)

    def xy(c):
        return (x0 + c[1] * STEP, y0 + c[2] * STEP)
    segs = vias = 0
    length = 0.0
    run = [path[0]]

    def flush(run):
        nonlocal segs, length
        pts = _simplify([xy(c) for c in run])
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
            t.SetWidth(MM(width)); t.SetNet(ni); t.SetLayer(LAYERS[run[0][0]])
            b.Add(t); segs += 1; length += math.hypot(c[0] - a[0], c[1] - a[1])
        if len(pts) == 1:                       # zero-length run: a single cell on this layer (via landing)
            pass
    for prev, cur in zip(path, path[1:]):
        if cur[0] != prev[0]:
            flush(run)
            v = pcbnew.PCB_VIA(b)
            vx, vy = xy(cur)
            v.SetPosition(pcbnew.VECTOR2I(MM(vx), MM(vy)))
            v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(ni)
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            b.Add(v); vias += 1
            run = [cur]
        else:
            run.append(cur)
    flush(run)
    print(f"join: {net}: {segs} segments, {vias} vias, {length:.1f} mm")
    return True


def repair_from_drc(b, drc_json):
    """For each net the DRC reports as unconnected, join the two clusters named by the report. GND: give via-less clusters a path to a via."""
    import json
    import re
    rep = json.load(open(drc_json, encoding="utf-8"))
    nets = []
    for u in rep.get("unconnected_items", []):
        for it in u.get("items", []):
            m = re.search(r"\[([^\]]+)\]", it.get("description", ""))
            if m and m.group(1) not in nets:
                nets.append(m.group(1))
    made = 0
    import gen_pcb
    heavy = set(gen_pcb.HIGH_CURRENT) | {"/" + n.lstrip("/") for n in gen_pcb.HIGH_CURRENT}
    # High-current paths are carried by power_copper.py's locked trunks and checked by power_check.py (DC resistance and via
    # current). What is still open on those nets here is a low-current branch (test point, sense resistor, small cap), so a
    # 0.3 mm join is fine; a missing trunk would still fail the power gate rather than hide behind this track.
    for net in nets:
        width = 0.3 if net in heavy else 0.2
        items, groups = open_clusters(b, net)
        has_via = lambda g: any(items[i][3] is None and items[i][2][0] == items[i][2][2] and items[i][2][1] == items[i][2][3] or
                                (items[i][3] is not None and len(items[i][1]) >= 3) for i in g)   # THT pad (any shape)
        if net == "GND":
            good = [g for g in groups if has_via(g)]
            bad = [g for g in groups if not has_via(g)]
            if not good:
                continue
            target = [items[i] for g in good for i in g]
            for g in bad:
                if any(items[i][3] for i in g):
                    made += join_clusters(b, net, [items[i] for i in g], target)
            continue
        if len(groups) < 2:
            continue
        groups.sort(key=lambda g: sum(1 for i in g))
        # join the smallest cluster to the biggest one (DRC lists open pairs; repeated rounds finish the rest)
        a_, b_ = [items[i] for i in groups[0]], [items[i] for i in groups[-1]]
        ok = join_clusters(b, net, a_, b_, width=width)
        if not ok:                     # boxed in near both ends: search a wider window (run 23: PWR_IRQ to header pin 13)
            ok = join_clusters(b, net, a_, b_, width=width, pad_margin=10.0)
        made += ok
    return made


def stitch_gnd_islands(b, layer=pcbnew.F_Cu, step=0.05, margin=0.28, hole_need=0.42):
    """Top-layer GND pour islands that touch a GND pad but have no via/through pad get a via (ties them to the L2/L5 planes).
    A candidate spot must lie inside the island (via disc), and clear other-net copper on every layer the via pierces (hole clearance)."""
    gnd = b.FindNet("GND")
    per, discs = _collect(b, "GND")
    rects_all = sum((per[l]["rects"] for l in VIA_LAYERS), [])
    segs_all = sum((per[l]["segs"] for l in VIA_LAYERS), [])
    vias = [(t.GetPosition().x, t.GetPosition().y) for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    pads_smd, pads_thru = [], []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() != "GND":
                continue
            (pads_thru if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) else pads_smd).append(p.GetPosition())
    added = 0
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != "GND" or z.GetLayer() != layer:
            continue
        ps = z.GetFilledPolysList(layer)
        for i in range(ps.OutlineCount()):
            outl = ps.COutline(i)
            inside = lambda pt: ps.Contains(pcbnew.VECTOR2I(int(pt[0]), int(pt[1])), i)
            if any(inside(v) for v in vias) or any(inside((q.x, q.y)) for q in pads_thru):
                continue
            touch = [q for q in pads_smd if inside((q.x, q.y))]
            if not touch:
                continue                       # copper without any pad: KiCad drops such islands anyway
            bb = outl.BBox()
            x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
            xs = np.arange(x0, x1 + step, step)
            ys = np.arange(y0, y1 + step, step)
            X, Y = np.meshgrid(xs, ys, indexing="ij")
            blocked = _mask(X, Y, rects_all, segs_all, discs, hole_need)
            blocked |= _mask(X, Y, _smd_pads(b, "GND"), [], [], VIA_D / 2 + 0.05)   # nearest-to-pad must not mean in the pad
            best = None
            for ii in range(len(xs)):
                for jj in range(len(ys)):
                    if blocked[ii, jj]:
                        continue
                    x, y = float(xs[ii]), float(ys[jj])
                    if not inside((MM(x), MM(y))):
                        continue
                    if not all(inside((MM(x + margin * math.cos(a_)), MM(y + margin * math.sin(a_)))) for a_ in [k * math.pi / 4 for k in range(8)]):
                        continue
                    d = min(math.hypot(x - TO(q.x), y - TO(q.y)) for q in touch)
                    if best is None or d < best[0]:
                        best = (d, x, y)
            if best:
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(MM(best[1]), MM(best[2])))
                v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(gnd)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                b.Add(v)
                vias.append((v.GetPosition().x, v.GetPosition().y))
                added += 1
                print(f"gnd island: via at ({best[1]:.2f}, {best[2]:.2f}) for a pour island touching a GND pad")
            else:
                print("gnd island: no clear spot for a via in an island that touches a GND pad "
                      f"(bbox {x0:.1f},{y0:.1f} - {x1:.1f},{y1:.1f} KiCad mm)")
    return added
