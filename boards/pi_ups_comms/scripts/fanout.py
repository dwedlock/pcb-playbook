"""Power fan-out: stub + via from every SMD GND pad to the L2 GND plane, and from every SMD pad of an L5 split rail into
its own L5 region (the via must sit fully inside that rail's region, else the pad is left to the router)."""
import math

import pcbnew

MM, TO = pcbnew.FromMM, pcbnew.ToMM
POWER = ("GND",)
VIA_D, VIA_DRILL, STUB_W = 0.55, 0.3, 0.3
CLR = 0.2            # clearance used for placement checks (rules are 0.15)
EDGE = 0.6           # via centre to board edge


TRACKS = []
STUBS = []
REGIONS = {}           # net -> [SHAPE_POLY_SET outline] of its L5 split zones
REGION_MARGIN = 0.35   # via copper edge to region outline (mm), on top of the via radius
INSIDE = None          # optional callable(x, y) -> bool: point inside the board outline (notches excluded)


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


class Box:
    def __init__(self, x0, y0, x1, y1, net=None):
        self.x0, self.y0, self.x1, self.y1, self.net = x0, y0, x1, y1, net

    def hit_circle(self, x, y, r):
        cx, cy = min(max(x, self.x0), self.x1), min(max(y, self.y0), self.y1)
        return math.hypot(x - cx, y - cy) < r


def pad_box(p):
    bb = p.GetBoundingBox()
    return Box(TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom()), p.GetNetname())


def fanout(b, keepouts=(), avoid_refs=(), inside=None, regions=None, via_keepouts=()):
    """keepouts: list of (x0, y0, x1, y1) mm where vias must not go (all but the first also block stubs);
    via_keepouts: rectangles that block vias only (e.g. the bare bottom heat pad)."""
    edge = b.GetBoardEdgesBoundingBox()
    ex0, ey0, ex1, ey1 = TO(edge.GetLeft()), TO(edge.GetTop()), TO(edge.GetRight()), TO(edge.GetBottom())
    pads = [(p, pad_box(p)) for fp in b.GetFootprints() for p in fp.Pads()
            if p.IsOnCopperLayer() or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH]   # skip paste-only apertures
    blocks = [Box(*k) for k in keepouts]
    stub_blocks = blocks[1:]   # keepouts[0] (GNSS) allows pad stubs; courtyards and via_keepouts added below are via-only
    blocks += [Box(*k) for k in via_keepouts]
    for fp in b.GetFootprints():
        if fp.GetReference() in avoid_refs:
            cy = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
            blocks.append(Box(TO(cy.GetLeft()), TO(cy.GetTop()), TO(cy.GetRight()), TO(cy.GetBottom())))
    # (x, y, net): start with the vias already on the board (pre-routed, locked) so new ones keep their hole spacing
    vias = [(TO(v.GetPosition().x), TO(v.GetPosition().y), v.GetNetname()) for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]
    global TRACKS, STUBS, INSIDE, REGIONS
    STUBS = []                        # this pass's own stubs: checked at the rule (0.13) + 0.02, not the wider CLR placement margin
    INSIDE = inside
    REGIONS = regions or {}
    TRACKS = [(TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2, t.GetNetname())
              for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    done = skipped = 0
    for fp in b.GetFootprints():
        fc = fp.GetPosition()
        for p in fp.Pads():
            net = p.GetNetname()
            smd = p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN)
            if (net not in POWER and net not in REGIONS) or not smd or not p.IsOnLayer(pcbnew.F_Cu):
                continue
            px, py = TO(p.GetPosition().x), TO(p.GetPosition().y)
            pb = pad_box(p)                   # bounding box, not GetSize(): custom-shape pads report only their anchor size
            if net in REGIONS and min(pb.x1 - pb.x0, pb.y1 - pb.y0) < 0.45:
                continue                      # fine-pitch IC pin: its decoupling caps carry the L5 vias, keep the escape space free
            if net in REGIONS and not near_region(px, py, net, 3.0):
                continue                      # this pad's rail has no L5 region nearby: the router connects it
            own = pad_box(p)
            ox, oy = px - TO(fc.x), py - TO(fc.y)
            dirs = []
            if abs(ox) > 0.05 or abs(oy) > 0.05:
                a = math.atan2(oy, ox)
                dirs.append((math.cos(a), math.sin(a)))
                if abs(ox) >= abs(oy):
                    dirs.append((math.copysign(1, ox), 0))
                else:
                    dirs.append((0, math.copysign(1, oy)))
            dirs += [(1, 0), (-1, 0), (0, 1), (0, -1), (0.7071, 0.7071), (-0.7071, 0.7071),
                     (0.7071, -0.7071), (-0.7071, -0.7071)]
            spot = None
            for dx, dy in dirs:
                for step in range(0, 25):
                    # start just outside the pad along this direction
                    hx = (own.x1 - own.x0) / 2 * abs(dx)
                    hy = (own.y1 - own.y0) / 2 * abs(dy)
                    d = max(hx, hy) + VIA_D / 2 + 0.12 + step * 0.1
                    vx, vy = px + dx * d, py + dy * d
                    if spot_ok(vx, vy, net, p, pads, vias, blocks, (ex0, ey0, ex1, ey1)) and \
                            stub_ok(px, py, vx, vy, net, p, pads, stub_blocks, vias):
                        spot = (vx, vy)
                        break
                if spot:
                    break
            if not spot:
                skipped += 1
                print(f"  fanout: no room for {fp.GetReference()} pad {p.GetNumber()} ({net})")
                continue
            add_via(b, spot, net, (px, py))
            vias.append((spot[0], spot[1], net))
            STUBS.append((px, py, spot[0], spot[1], STUB_W / 2, net))    # later pads' vias and stubs keep clear of this stub
            done += 1
    print(f"fanout: {done} vias, {skipped} pads skipped")


def in_region(x, y, net, margin):
    """Via disc (radius VIA_D/2 + margin) fully inside one of the net's L5 region outlines."""
    rr = VIA_D / 2 + margin
    pts = [(x, y)] + [(x + rr * math.cos(k * math.pi / 4), y + rr * math.sin(k * math.pi / 4)) for k in range(8)]
    return any(all(o.Contains(pcbnew.VECTOR2I(MM(px), MM(py))) for px, py in pts) for o in REGIONS.get(net, []))


def near_region(x, y, net, dist):
    return any(in_region(x + dx, y + dy, net, 0.0) for dx in (-dist, 0, dist) for dy in (-dist, 0, dist))


def spot_ok(x, y, net, own, pads, vias, blocks, edge):
    r = VIA_D / 2 + CLR
    if net in REGIONS and not in_region(x, y, net, REGION_MARGIN):
        return False
    if INSIDE and not all(INSIDE(x + dx, y + dy) for dx, dy in ((0, 0), (0.9, 0), (-0.9, 0), (0, 0.9), (0, -0.9))):
        return False
    if not (edge[0] + EDGE < x < edge[2] - EDGE and edge[1] + EDGE < y < edge[3] - EDGE):
        return False
    for p, bx in pads:
        if p is own:
            if bx.hit_circle(x, y, VIA_D / 2 + 0.05):   # no via-in-pad
                return False
            continue
        if bx.hit_circle(x, y, VIA_D / 2 + (0.1 if bx.net == net else CLR)):
            return False
    for vx, vy, vn in vias:
        if math.hypot(x - vx, y - vy) < VIA_D + (0.15 if vn == net else CLR) + 0.05:
            return False
    if any(tn != net and seg_dist(x, y, *t[:4]) < VIA_D / 2 + t[4] + CLR for *t, tn in TRACKS):
        return False
    if any(tn != net and seg_dist(x, y, *t[:4]) < VIA_D / 2 + t[4] + 0.15 for *t, tn in STUBS):
        return False
    return not any(bx.hit_circle(x, y, VIA_D / 2) for bx in blocks)


def stub_ok(x0, y0, x1, y1, net, own, pads, blocks=(), vias=()):
    n = max(2, int(math.hypot(x1 - x0, y1 - y0) / 0.05))
    r = STUB_W / 2 + CLR
    for i in range(n + 1):
        x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
        for p, bx in pads:
            if p is not own and bx.net != net and bx.hit_circle(x, y, r):
                return False
        if any(bx.hit_circle(x, y, STUB_W / 2) for bx in blocks):
            return False
        if any(tn != net and seg_dist(x, y, *t[:4]) < STUB_W / 2 + t[4] + CLR for *t, tn in TRACKS):
            return False
        if any(tn != net and seg_dist(x, y, *t[:4]) < STUB_W / 2 + t[4] + 0.15 for *t, tn in STUBS):
            return False
        if any(vn != net and math.hypot(x - vx, y - vy) < STUB_W / 2 + VIA_D / 2 + 0.15 for vx, vy, vn in vias):
            return False           # other-net vias, pre-routed or placed earlier in this pass (a +5V stub once passed 0.12 mm from one);
                                   # rule 0.13 + 0.02: the 0.2 placement margin here cost U7's GND pad its only via
    return True


def add_via(b, spot, net, frm):
    ni = b.FindNet(net)
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(spot[0]), MM(spot[1])))
    v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(ni)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    b.Add(v)
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(frm[0]), MM(frm[1]))); t.SetEnd(v.GetPosition())
    t.SetWidth(MM(STUB_W)); t.SetLayer(pcbnew.F_Cu); t.SetNet(ni)
    b.Add(t)
