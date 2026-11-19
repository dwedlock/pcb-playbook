"""GND stitching vias: board perimeter + ring around the SAM-M10Q. Run after routing."""
import math

import pcbnew
from fanout import Box, pad_box, VIA_D, VIA_DRILL

MM, TO = pcbnew.FromMM, pcbnew.ToMM
CLR = 0.25


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def candidates(x0, y0, x1, y1, pitch):
    pts = []
    for x0_, y0_, x1_, y1_ in [(x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)]:
        n = max(1, int(math.hypot(x1_ - x0_, y1_ - y0_) / pitch))
        pts += [(x0_ + (x1_ - x0_) * i / n, y0_ + (y1_ - y0_) * i / n) for i in range(n)]
    return pts


def outline_candidates(outline, inset, pitch):
    """Points every `pitch` mm along the board outline (KiCad mm, notches and corner arcs included) shrunk by `inset` mm."""
    ps = pcbnew.SHAPE_POLY_SET(); ps.NewOutline()
    for x, y in outline:
        ps.Append(MM(x), MM(y))
    ps.Inflate(-MM(inset), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, MM(0.005))
    pts = []
    for k in range(ps.OutlineCount()):
        c = ps.Outline(k)
        n = c.PointCount()
        carry = 0.0
        for i in range(n):
            a, e = c.CPoint(i), c.CPoint((i + 1) % n)
            ax, ay, ex, ey = TO(a.x), TO(a.y), TO(e.x), TO(e.y)
            L = math.hypot(ex - ax, ey - ay)
            d = carry
            while d < L:
                pts.append((ax + (ex - ax) * d / L, ay + (ey - ay) * d / L))
                d += pitch
            carry = d - L
    return pts


def stitch(b, gnss_center, board=(10, 10, 75, 94), keepouts=(), inside=lambda x, y: True, outline=None):
    """outline: board outline points (KiCad mm). When given, the edge fence follows it 1.0 mm inside (notches and corner arcs
    included), so the vias land in the 2 mm L5 GND frame; the old fence walked only the bounding rectangle (L5 review EMC-5)."""
    gnd = b.FindNet("GND")
    pads = [(p, pad_box(p)) for fp in b.GetFootprints() for p in fp.Pads()
            if p.IsOnCopperLayer() or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH]
    court = []
    for fp in b.GetFootprints():   # stay out of part courtyards entirely
        for layer in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
            bb = fp.GetCourtyard(layer).BBox()
            if bb.GetWidth() > 0:
                court.append(Box(TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())))
    tracks = [(TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2)
              for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    vias = [(TO(v.GetPosition().x), TO(v.GetPosition().y)) for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]
    bx0, by0, bx1, by1 = board
    cx, cy = gnss_center
    edge = outline_candidates(outline, 1.0, 3.0) if outline else candidates(bx0 + 1.2, by0 + 1.2, bx1 - 1.2, by1 - 1.2, 3.0)
    ring = candidates(cx - 9.0, cy - 9.0, cx + 9.0, cy + 9.0, 1.8)
    r = VIA_D / 2
    added = 0
    for k, (x, y) in enumerate(edge + ring):
        if k >= len(edge) or not outline:      # rectangle / GNSS-ring candidates: keep 1.2 mm inside the outline
            if not (inside(x, y) and inside(x - 1.2, y) and inside(x + 1.2, y) and inside(x, y - 1.2) and inside(x, y + 1.2)):
                continue
        elif not inside(x, y):
            continue
        if any(bx.hit_circle(x, y, r + CLR) for _, bx in pads) or any(c.hit_circle(x, y, r + 0.05) for c in court):
            continue
        if any(Box(*k).hit_circle(x, y, r) for k in keepouts):
            continue
        if any(seg_dist(x, y, *t[:4]) < r + t[4] + CLR for t in tracks):
            continue
        if any(math.hypot(x - vx, y - vy) < VIA_D + CLR for vx, vy in vias):
            continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(gnd)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        b.Add(v)
        vias.append((x, y))
        added += 1
    print("stitching vias:", added)


def heat_vias(b, box, pitch=1.6):
    """GND via array under the exposed bottom heat pad (KiCad mm box): ties it to L2/L5 and the top pour."""
    gnd = b.FindNet("GND")
    pads = [(p, pad_box(p)) for fp in b.GetFootprints() for p in fp.Pads() if p.IsOnCopperLayer()]
    tracks = [(TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2)
              for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    vias = [(TO(v.GetPosition().x), TO(v.GetPosition().y)) for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]
    x0, y0, x1, y1 = box
    r = VIA_D / 2
    added = 0
    y = y0 + 0.8
    while y < y1 - 0.5:
        x = x0 + 0.8
        while x < x1 - 0.5:
            ok = not any(bx.hit_circle(x, y, r + (0.1 if bx.net == "GND" else CLR)) for _, bx in pads)
            ok = ok and not any(seg_dist(x, y, *t[:4]) < r + t[4] + CLR for t in tracks)
            ok = ok and not any(math.hypot(x - vx, y - vy) < VIA_D + CLR for vx, vy in vias)
            if ok:
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
                v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(gnd)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                b.Add(v)
                vias.append((x, y)); added += 1
            x += pitch
        y += pitch
    print("heat-pad vias:", added)
