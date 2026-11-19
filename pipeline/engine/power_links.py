"""Gate B power copper (list 9 part F): wide L1 links between the power pads of each block, as TI's layout examples draw
them (the battery line J1-F2-Q1-Q2-R31-charger BAT as one straight run, each converter cell's input and output), and L6
trunks with via arrays for the rails that cross the board (VBUS_CHG, VSYS, 5V_SW, VBUS_IN, SOLAR_IN, SOLAR_D). The L1
links are zones of the rail's own net, above every other zone in priority and locked; the L6 trunks are tracks only
(list 13, the owner: "It looks messy"): one width per trunk, every run horizontal or vertical with 45 degree corners, the
long ones side by side in one corridor, and one short neck from each array via the run does not pass over. Two steps:
  power_links.py arrays   after route_scripted, before the fan-out: the via arrays and a lead track from each via to
                          its pad, and each L6 trunk as tracks along its points with its necks (all locked), so the
                          fan-out, patches and joins route round them (the first trial put everything last: a GND
                          fan-out via had taken the only spot at U2.6, and a VBAT join on L6 cut the VSYS trunk in two).
                          A trunk segment or neck that does not fit at its width stops gate B (no narrowing: list 13)
  power_links.py zones    last, after power_pours: the L1 link zones (and the one rectangular L6 zone, at the eFuses),
                          filled round everything already on the board (the gate B routers treat tracks, not zone
                          fills, as obstacles, so nothing later cuts them); then the vias named in UPGRADE grow to
                          0.6/0.3 mm where they fit, and kicad-cli refills. Rails that L5 islands and the fan-out already
                          carry keep them; these links run in parallel. The power gate (power_gate.py) then measures
                          every path.

Anchors of a link: a pad (role, pad number), a point (x, y) in the board frame (a disc of the link's width), or the
name of a via array. A link's copper is the convex hull of each pair of consecutive anchors, plus the anchors
themselves; KiCad's fill keeps every clearance from that outline. Via arrays (ARRAYS) are placed here: the nearest
spots round their anchor pad where a HighCurrent via (0.6/0.3 mm, 1.5 A by the power gate's rule) passes the exact
check (power_patch's rules: class clearances and the voltage spacing's gaps (power_patch.gap_to), hole to hole, hole
clearance, no via in a pad, rule areas, the escape lanes) and a 0.4 mm lead from the pad to it does too, so the link
between them can always fill. A lead that would lie along the lead of a via of the array already laid starts at that
via: no stretch of copper is laid twice.

Run with KiCad's python (run_gate_b.sh). The arrays' vias are recorded in gateB/power_links.json between the steps."""
import json
import math
import os
import subprocess
import sys
import tempfile
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import netnames as NN                                         # noqa: E402
import power_patch as PP                                      # noqa: E402
import power_stage as PS                                      # noqa: E402
import toolpaths                                              # noqa: E402
from design import ROLE                                       # noqa: E402

TO, MM = pcbnew.ToMM, pcbnew.FromMM
BX0, BY0, H = 20.0, 20.0, PS.H
VIA_D, VIA_DRILL = 0.6, 0.3          # the HighCurrent class via
STEP = 0.1                           # via search grid (mm)
LEAD = 0.4                           # mm: the test lead from the anchor pad to a candidate via
EDGE = 0.6                           # mm: link copper inside the board edge (JLC 0.3 + margin)
PRIO = 300                           # above the L5 islands (~100), pours (200+) and GND planes (0)
ZONE_CLR = 0.2                       # mm: a link zone's own clearance (its fill keeps the larger of this and the rules)
ESC_GAP = 0.2                        # mm: a link zone keeps this off other nets' escape channels

# via arrays: name -> (net, anchor pad (role, pad), vias, search radius mm past the pad's edge, side or None
# [, (diameter, drill) mm]). Side (board frame: N up, E right): only spots within 60 degrees of that direction from the
# pad's centre (keeps an array off another rail's trunk). The optional size (default the HighCurrent 0.6 / 0.3) is for
# a via that carries more than 1.5 A: the power gate allows 1.5 A per 0.3 mm of drill, so 0.8 / 0.4 carries 2.0 A
# (cs_probe 2026-11-13: USB-C OUT's vias at 7.6 A, the breaker's top). The spots are searched at that size.
ARRAYS = BC.get("POWER_LINK_ARRAYS", {})     # board.py: name -> (net, anchor, vias, radius mm, side[, (d, drill)])
SIDES = {"N": 90, "NE": 45, "E": 0, "SE": -45, "S": -90, "SW": -135, "W": 180, "NW": 135}

# links: (name, net, layer 'F' (L1) / 'B' (L6), [anchors], width mm of point anchors)
LINKS = list(BC.get("POWER_LINKS", []))     # board.py: (name, net, layer 'F' / 'B', [anchors], width mm)


# ---- L6 trunks (list 13, the owner: "Is the power routed as tracks or zones. It looks messy"): tracks only, laid in the
# arrays step before any router, so later copper goes round them and nothing fills round them. One width per trunk,
# set by its POWER_BUDGET section 8 current and drop limit; every run horizontal or vertical with 45 degree corners
# (short 45s at a pad or via end); the long trunks side by side in one corridor, VBUS_CHG at y 47.2 and 5V_SW at
# y 51.45 (4.25 mm pitch, 0.6 mm apart) from x 59.5 to x 101. Points are board frame; necks: the arrays whose vias each
# get one short neck to the run unless the run already covers them (necks()); zone: the one rectangular L6 zone (KiCad
# fills it round everything, after the routers). (name, net, "B", [points], width mm, {necks, zone})
TRUNKS = list(BC.get("POWER_TRUNKS", []))   # board.py: (name, net, "B", [points], width mm, {necks, zone})
LINKS += TRUNKS
# a trunk's layer: "B" the bottom, or an inner layer by name (cs_cam, 4 layers: VSYS's horizontal run on L4 and its
# vertical run on L3, "In2", the vertical layer, so each crosses the other layer's signals at right angles)
TRUNK_LAYERS = {"B": pcbnew.B_Cu, "In1": pcbnew.In1_Cu, "In2": pcbnew.In2_Cu, "In3": pcbnew.In3_Cu, "In4": pcbnew.In4_Cu}


def K(x, y):
    return BX0 + x, BY0 + H - y


def octagon(cx, cy, r):
    """KiCad mm points of an octagon round (cx, cy) KiCad mm, circumscribing a circle of radius r."""
    R = r / math.cos(math.pi / 8)
    return [(cx + R * math.cos(math.pi / 8 + k * math.pi / 4), cy + R * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)]


def hull(pts):
    pts = sorted(set((round(x, 4), round(y, 4)) for x, y in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def oct_hull(pts):
    """The smallest convex outline with edges at 0/45/90 degrees round pts (board.py COPPER_OCTILINEAR: copper_style
    zone_edge; a convex hull of two pads off each other's axes has skewed edges). Contains hull(pts)."""
    dirs = [(math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)) for k in range(8)]
    h = [max(x * u + y * v for x, y in pts) for u, v in dirs]
    out = []
    for k in range(8):
        (u0, v0), (u1, v1), h0, h1 = dirs[k], dirs[(k + 1) % 8], h[k], h[(k + 1) % 8]
        det = u0 * v1 - v0 * u1
        q = ((h0 * v1 - v0 * h1) / det, (u0 * h1 - h0 * u1) / det)
        if not out or math.dist(q, out[-1]) > 1e-4:
            out.append(q)
    if len(out) > 1 and math.dist(out[0], out[-1]) <= 1e-4:
        out.pop()
    return out


def poly(pts):
    ps = pcbnew.SHAPE_POLY_SET(); ps.NewOutline()
    for x, y in pts:
        ps.Append(MM(x), MM(y))
    return ps


class Board:
    def __init__(self, b):
        self.b = b
        self.fps = {fp.GetReference(): fp for fp in b.GetFootprints()}
        self.keep = PP.keepouts(b)                     # rule areas + escape lanes (boxes)
        self.arrays = {}

    def pad(self, role, num):
        fp = self.fps[ROLE[role]]
        for p in fp.Pads():
            if p.GetNumber() == num:
                return p
        raise SystemExit(f"power_links: no pad {ROLE[role]}.{num} ({role})")

    def pad_pts(self, p, layer):
        ps = pcbnew.SHAPE_POLY_SET()
        p.TransformShapeToPolygon(ps, layer, 0, MM(0.005), pcbnew.ERROR_OUTSIDE)
        return [(TO(ps.Outline(i).CPoint(k).x), TO(ps.Outline(i).CPoint(k).y))
                for i in range(ps.OutlineCount()) for k in range(ps.Outline(i).PointCount())]

    def anchor_pts(self, a, layer, w):
        if isinstance(a, str):
            vias = self.arrays.get(a, [])
            if not vias:
                return []
            return [q for v in vias for q in octagon(TO(v.GetPosition().x), TO(v.GetPosition().y), VIA_D / 2)]
        if isinstance(a[0], str):
            return self.pad_pts(self.pad(*a), layer)
        kx, ky = K(*a)
        return octagon(kx, ky, w / 2)


def local_violations(b, items, net, near, keep):
    """power_patch.exact_violations restricted to the copper `near` (pads, tracks/vias pre-filtered to a window): the
    same rules, without walking the whole board for every candidate. The gap to another net's copper is
    power_patch.gap_to, as there: until 2026-11-15 this kept the class clearance alone, so on cs_probe a via and four
    leads at USB-C OUT lay closer to a pad than the voltage spacing allows (0.17 to 0.24 mm where the rules ask 0.20
    and 0.25), and the pours step's DRC pass took them off again (test_local_gaps.py)."""
    pads, tracks = near
    cu = list(b.GetEnabledLayers().CuStack())
    h2h, hcl = MM(PP.rules()["hole_to_hole"]) - 1, MM(PP.rules()["hole_clearance"]) - 1
    out = []
    for it in items:
        via = it.GetClass() == "PCB_VIA"
        lays = cu if via else [it.GetLayer()]

        def shape(o, lay):
            if o.GetClass() == "PCB_VIA":
                return pcbnew.SHAPE_SEGMENT(o.GetPosition(), o.GetPosition(), o.GetWidth(pcbnew.F_Cu))
            return o.GetEffectiveShape(lay)
        ib = it.GetBoundingBox(); ib.Inflate(MM(1.0))
        for o, n in pads + tracks:
            if o is it or not ib.Intersects(o.GetBoundingBox()):
                continue
            if n == net and n:
                if via and o.GetClass() == "PAD" and not PP.via_ok_pad(o) and \
                        any(o.IsOnLayer(l) and shape(o, l).Collide(shape(it, l), MM(0.05)) for l in cu):
                    out.append("via in/at own pad")
                continue
            # the gap exact_violations keeps, voltage spacing and a pad's own clearance included (PP.gap_to)
            req = MM(PP.gap_to(b, it, o, net, n, PP.pair_clearance(net, n) + PP.MARGIN)) - 1
            if any(o.IsOnLayer(l) and shape(o, l).Collide(shape(it, l), req) for l in lays):
                out.append(f"clearance to {n or 'no-net'}")
        if via:
            vh = pcbnew.SHAPE_SEGMENT(it.GetPosition(), it.GetPosition(), it.GetDrillValue())
            for o, n in pads + tracks:
                if o is it:
                    continue
                if o.GetClass() == "PCB_VIA":
                    oh = pcbnew.SHAPE_SEGMENT(o.GetPosition(), o.GetPosition(), o.GetDrillValue())
                elif o.GetClass() == "PAD" and o.HasHole():
                    oh = o.GetEffectiveHoleShape()
                else:
                    continue
                if oh.Collide(vh, h2h):
                    out.append("hole to hole")
        for o, n in pads:
            if o.GetClass() == "PAD" and o.HasHole() and (n != net or not n or o.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH):
                if any(shape(it, l).Collide(o.GetEffectiveHoleShape(), hcl) for l in lays):
                    out.append("hole clearance")
        x, y = TO(it.GetPosition().x), TO(it.GetPosition().y)
        for x0, y0, x1, y1, klays, no_tr, no_via, allow, kind in keep:
            if via and no_via and x0 - VIA_D / 2 < x < x1 + VIA_D / 2 and y0 - VIA_D / 2 < y < y1 + VIA_D / 2:
                out.append(f"via in a {kind} keep-out")
            elif not via and no_tr and it.GetLayer() in klays and PP._seg_rect(
                    TO(it.GetStart().x), TO(it.GetStart().y), TO(it.GetEnd().x), TO(it.GetEnd().y), x0, y0, x1, y1) < TO(it.GetWidth()) / 2:
                out.append(f"track in a {kind} keep-out")
        if out:
            return out
    return out


INSIDE = 0.2                         # mm: an array via's centre at least this far inside its net's inner-layer zone
ON_LINE = 0.05                       # mm: a lead's line this close to an earlier array via's centre runs along its lead


def trunk_fed(name):
    """True if array `name` is an anchor or a neck of a trunk or link on the bottom layer or an inner layer
    (TRUNK_LAYERS): its vias feed that copper, not a zone of their net."""
    for _name, _net, side, anchors, _w, *opt in LINKS:
        if side in TRUNK_LAYERS and (name in anchors or name in (opt[0] if opt else {}).get("necks", ())):
            return True
    return False


def inner_outline(b, net):
    """The outlines of `net`'s copper zones on the inner layers (its L5 islands and corridors, an inner plane), less
    INSIDE all round, as one SHAPE_POLY_SET; empty when the net has none."""
    out = pcbnew.SHAPE_POLY_SET()
    for z in b.Zones():
        if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != NN.bare(net):
            continue
        if any(l not in (pcbnew.F_Cu, pcbnew.B_Cu) for l in z.GetLayerSet().CuStack()):
            out.BooleanAdd(z.Outline())
    if out.OutlineCount():
        out.Inflate(-MM(INSIDE), pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, MM(0.005))
    return out


def place_array(B, name):
    b = B.b
    net, anchor, n, radius, side, *size = ARRAYS[name]
    vd, vh = size[0] if size else (VIA_D, VIA_DRILL)
    # an array's vias are for its net's inner copper (an L5 island or corridor, a plane) unless they feed a trunk: the
    # spots over that copper go first, nearest first, and a spot off it only when none over it passes. A nearer spot
    # off it left a via with copper on L1 alone, and the dangling step took it off (cs_probe 2026-11-14: J4's 0.8 mm
    # VBUS vias sat 0.6 mm east of the L5 PT_VOUT corridor, so the pass-through's 7.6 A had no via at J4)
    zone_in = None if trunk_fed(name) else inner_outline(b, net)
    point = not isinstance(anchor[0], str)
    if point:                                   # a board-frame spot: vias round it, no lead to a pad
        p = None
        px0, py0 = K(*anchor)
        px1, py1 = px0, py0
        ni = NN.find(b, net)
        role, num = "point", f"({anchor[0]}, {anchor[1]})"
    else:
        role, num = anchor
        p = B.pad(role, num)
        ni = p.GetNet()
        bb = p.GetBoundingBox()
        px0, py0, px1, py1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
    win = pcbnew.BOX2I(pcbnew.VECTOR2I(MM(px0 - radius - 2), MM(py0 - radius - 2)),
                       pcbnew.VECTOR2I(MM(px1 - px0 + 2 * radius + 4), MM(py1 - py0 + 2 * radius + 4)))
    pads = [(q, NN.bare(q.GetNetname())) for fp in b.GetFootprints() for q in fp.Pads()
            if win.Intersects(q.GetBoundingBox())]
    tracks = [(t, NN.bare(t.GetNetname())) for t in b.GetTracks() if win.Intersects(t.GetBoundingBox())]
    pshape = p.GetEffectiveShape(pcbnew.F_Cu) if p else None
    lead = min(LEAD, TO(min(p.GetSize(pcbnew.F_Cu).x, p.GetSize(pcbnew.F_Cu).y))) if p else LEAD   # no wider than the pin
    cands = []
    # the grid is centred on the pad (a corner-anchored grid missed U2.6's only spot, on the pin's centre line)
    pcx, pcy = (px0 + px1) / 2, (py0 + py1) / 2
    kx = int(math.ceil(((px1 - px0) / 2 + radius + vd) / STEP))
    ky = int(math.ceil(((py1 - py0) / 2 + radius + vd) / STEP))
    for i in range(-kx, kx + 1):
        for j in range(-ky, ky + 1):
            x, y = pcx + i * STEP, pcy + j * STEP
            dx = max(px0 - x, 0, x - px1)
            dy = max(py0 - y, 0, y - py1)
            d = math.hypot(dx, dy)
            if (vd / 2 + 0.2 if p else 0.0) <= d <= radius:
                if side:
                    a = math.degrees(math.atan2(-(y - (py0 + py1) / 2), x - (px0 + px1) / 2))   # board frame: y up
                    if abs((a - SIDES[side] + 180) % 360 - 180) > 60:
                        continue
                cands.append((d, x, y))
    if zone_in is not None and zone_in.OutlineCount():
        cands.sort(key=lambda c: (not zone_in.Contains(pcbnew.VECTOR2I(MM(c[1]), MM(c[2]))), c[0]))
    else:
        cands.sort()
    made = []
    for d, x, y in cands:
        if len(made) == n:
            break
        if not PS.inside_board(*Bf(x, y), EDGE + vd / 2):
            continue
        if any(math.hypot(x - TO(v.GetPosition().x), y - TO(v.GetPosition().y)) < vh + PP.rules()["hole_to_hole"] for v in made):
            continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetWidth(MM(vd)); v.SetDrill(MM(vh)); v.SetNet(ni)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        # the test lead: from the nearest point of the pad's copper to the via, on L1 (all parts are on top); if that
        # lead fails, once more from lead/2 inside the pad's edges, so that its whole width starts on the pad
        # (cs_probe 2026-11-14: J4.A4's leads started 0.1 mm inside the pad's north edge and passed 0.05 mm from the
        # SBU2 pad beside it, so every spot north of the pad's centre line failed on the lead alone)
        starts = [(min(max(x, px0 + 0.1), px1 - 0.1), min(max(y, py0 + 0.1), py1 - 0.1))]
        if p is not None:
            ix, iy = min(lead / 2, (px1 - px0) / 2), min(lead / 2, (py1 - py0) / 2)
            inset = (min(max(x, px0 + ix), px1 - ix), min(max(y, py0 + iy), py1 - iy))
            if inset != starts[0]:
                starts.append(inset)
        t = None
        for cx, cy in starts:
            tt = pcbnew.PCB_TRACK(b)
            tt.SetStart(pcbnew.VECTOR2I(MM(cx), MM(cy))); tt.SetEnd(pcbnew.VECTOR2I(MM(x), MM(y)))
            tt.SetWidth(MM(lead)); tt.SetLayer(pcbnew.F_Cu); tt.SetNet(ni)
            if p is not None and not pshape.Collide(pcbnew.SHAPE_SEGMENT(tt.GetStart(), tt.GetStart(), MM(0.01)), 0):
                continue
            if local_violations(b, [v, tt] if p is not None else [v], NN.bare(net), (pads, tracks), B.keep):
                continue
            t = tt
            break
        if t is None:
            continue
        b.Add(v)
        v.SetLocked(True)
        made.append(v)
        tracks.append((v, NN.bare(net)))
        if p is None:
            continue
        # no copper twice: a lead whose line runs through the centre of a via of this array already laid lies along
        # that via's own lead, so it starts at that via (the one nearest the new via), not at the pad again, when that
        # shorter lead passes too. cs_probe 2026-11-15: J4.A9's three vias stood in a row, two of their leads ran from
        # one point of the pad along one line, and the power gate read the two as one 4.95 mm run that carried the
        # current of the pad's end (+55 C)
        s0, e0 = t.GetStart(), t.GetEnd()
        L2 = float(e0.x - s0.x) ** 2 + float(e0.y - s0.y) ** 2
        on_line = []
        for u in made[:-1]:
            k = ((u.GetPosition().x - s0.x) * float(e0.x - s0.x) + (u.GetPosition().y - s0.y) * float(e0.y - s0.y)) / L2 \
                if L2 else -1.0
            off = math.hypot(s0.x + k * (e0.x - s0.x) - u.GetPosition().x, s0.y + k * (e0.y - s0.y) - u.GetPosition().y)
            if 0 < k < 1 and off <= MM(ON_LINE):
                on_line.append((k, u))
        if on_line:
            u = max(on_line, key=lambda q: q[0])[1]
            tt = pcbnew.PCB_TRACK(b)
            tt.SetStart(u.GetPosition()); tt.SetEnd(e0)
            tt.SetWidth(MM(lead)); tt.SetLayer(pcbnew.F_Cu); tt.SetNet(ni)
            if not local_violations(b, [tt], NN.bare(net), (pads, tracks), B.keep):
                t = tt
        for lw in (0.8, 0.6, lead):               # the widest lead that passes, kept as a real track
            t.SetWidth(MM(lw))
            if lw == lead or not local_violations(b, [t], NN.bare(net), (pads, tracks), B.keep):
                break
        b.Add(t)
        t.SetLocked(True)
        tracks.append((t, NN.bare(net)))
    B.arrays[name] = made
    off = [v for v in made if zone_in is not None and zone_in.OutlineCount() and not zone_in.Contains(v.GetPosition())]
    print(f"  array {name:8} {net:9}: {len(made)}/{n} vias round {ROLE[role] if not point else 'point'}.{num}" +
          (": " + " ".join(f"({TO(v.GetPosition().x) - BX0:.2f}, {BY0 + H - TO(v.GetPosition().y):.2f})" for v in made)) +
          (f"; {len(off)} off {net}'s inner-layer zone (no spot over it passed)" if off else ""))
    return len(made) == n


YIELDED = []                               # fan-out vias the trunks displaced (printed by main)


def trunk_tracks(B, name, net, anchors, w, layer=pcbnew.B_Cu):
    """An L6 trunk laid as tracks: each segment between consecutive anchors (a pad's centre, a point, or the via of an
    array nearest the segment's other end) at the trunk's one width (list 13: no narrowing; a segment that does not fit
    is reported and stops gate B). Returns (segments laid, segments that did not fit, the tracks)."""
    b = B.b
    ni = NN.find(b, net)

    def pos(a, toward):
        if isinstance(a, str):
            vs = B.arrays.get(a, [])
            if not vs:
                return None
            return min(((TO(v.GetPosition().x), TO(v.GetPosition().y)) for v in vs),
                       key=lambda q: math.hypot(q[0] - toward[0], q[1] - toward[1]) if toward else 0)
        if isinstance(a[0], str):
            c = B.pad(*a).GetPosition()
            return TO(c.x), TO(c.y)
        return K(*a)
    rough = [pos(a, None) for a in anchors]
    pts = []
    for k, a in enumerate(anchors):
        nxt = next((q for q in rough[k + 1:] if q), None) if k < len(anchors) - 1 else None
        prv = next((q for q in reversed(rough[:k]) if q), None)
        q = pos(a, nxt or prv)
        if q:
            pts.append(q)
    laid, left, made = 0, 0, []
    for (ax, ay), (cx, cy) in zip(pts, pts[1:]):
        win = pcbnew.BOX2I(pcbnew.VECTOR2I(MM(min(ax, cx) - w - 2), MM(min(ay, cy) - w - 2)),
                           pcbnew.VECTOR2I(MM(abs(ax - cx) + 2 * w + 4), MM(abs(ay - cy) + 2 * w + 4)))
        def near_now(win=win):
            return ([(q, NN.bare(q.GetNetname())) for fp in b.GetFootprints() for q in fp.Pads()
                     if win.Intersects(q.GetBoundingBox())],
                    [(t, NN.bare(t.GetNetname())) for t in b.GetTracks() if win.Intersects(t.GetBoundingBox())])
        near = near_now()
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay))); t.SetEnd(pcbnew.VECTOR2I(MM(cx), MM(cy)))
        t.SetLayer(layer); t.SetNet(ni)
        t.SetWidth(MM(w))
        why = local_violations(b, [t], NN.bare(net), near, B.keep)
        if why:                                  # gate A's fan-out vias give way to a power trunk
            import fanout_ic
            why = fanout_ic.yield_to(b, [t], lambda: local_violations(b, [t], NN.bare(net), near_now(), B.keep),
                                     f"trunk {name}", YIELDED, radius=w / 2 + 0.8) and why
        if why:
            left += 1
            print(f"  trunk {name}: segment ({ax - BX0:.2f}, {BY0 + H - ay:.2f}) -> ({cx - BX0:.2f}, {BY0 + H - cy:.2f}) "
                  f"does not fit at {w} mm: {why[0]}")
            continue
        b.Add(t)
        t.SetLocked(True)
        laid += 1
        made.append(t)
    return laid, left, made


NECK_W = (1.0, 0.6, 0.4)       # mm: a neck's width, the widest that fits (and never wider than its trunk)


def necks(B, name, net, arrays, w, run, layer=pcbnew.B_Cu):
    """list 13 item 4: each via of the trunk's arrays that its run does not already touch gets one short neck to the
    run: straight across (horizontal or vertical) to the nearest run segment that line meets, else to the run's
    nearest point; the widest of NECK_W (at most the trunk's width) that passes the exact check. Returns (necks laid,
    vias left without one)."""
    b = B.b
    ni = NN.find(b, net)
    segs = [((TO(t.GetStart().x), TO(t.GetStart().y)), (TO(t.GetEnd().x), TO(t.GetEnd().y)), TO(t.GetWidth())) for t in run]
    laid, left = 0, 0
    for a in arrays:
        for v in B.arrays.get(a, []):
            vx, vy = TO(v.GetPosition().x), TO(v.GetPosition().y)
            vs = pcbnew.SHAPE_SEGMENT(v.GetPosition(), v.GetPosition(), v.GetWidth(pcbnew.F_Cu))
            if any(t.GetEffectiveShape(layer).Collide(vs, 0) for t in run):
                continue
            if not segs:                       # the trunk laid no segment (each one that failed is already reported)
                left += 1
                print(f"  neck {name}: array {a} via ({vx - BX0:.2f}, {BY0 + H - vy:.2f}) has no trunk to join")
                continue
            ends = []
            for (x0, y0), (x1, y1), _ in segs:
                if abs(y0 - y1) < 1e-6 and min(x0, x1) - 1e-6 <= vx <= max(x0, x1) + 1e-6:
                    ends.append((abs(vy - y0), (vx, y0)))          # straight down/up onto a horizontal run
                if abs(x0 - x1) < 1e-6 and min(y0, y1) - 1e-6 <= vy <= max(y0, y1) + 1e-6:
                    ends.append((abs(vx - x0), (x0, vy)))          # straight across onto a vertical run
            if not ends:
                def foot(p, q):
                    (x0, y0), (x1, y1) = p, q
                    L2 = (x1 - x0) ** 2 + (y1 - y0) ** 2
                    u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((vx - x0) * (x1 - x0) + (vy - y0) * (y1 - y0)) / L2))
                    return x0 + u * (x1 - x0), y0 + u * (y1 - y0)
                ends = [(math.hypot(vx - fx, vy - fy), (fx, fy)) for (fx, fy) in (foot(p, q) for p, q, _ in segs)]
            _, (ex, ey) = min(ends)
            win = pcbnew.BOX2I(pcbnew.VECTOR2I(MM(min(vx, ex) - 3), MM(min(vy, ey) - 3)),
                               pcbnew.VECTOR2I(MM(abs(vx - ex) + 6), MM(abs(vy - ey) + 6)))
            near = ([(q, NN.bare(q.GetNetname())) for fp in b.GetFootprints() for q in fp.Pads() if win.Intersects(q.GetBoundingBox())],
                    [(o, NN.bare(o.GetNetname())) for o in b.GetTracks() if win.Intersects(o.GetBoundingBox())])
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(vx), MM(vy))); t.SetEnd(pcbnew.VECTOR2I(MM(ex), MM(ey)))
            t.SetLayer(layer); t.SetNet(ni)
            ok = False
            for nw in [x for x in NECK_W if x <= w + 1e-6] or [w]:
                t.SetWidth(MM(nw))
                if not local_violations(b, [t], NN.bare(net), near, B.keep):
                    ok = True
                    break
            if not ok:
                left += 1
                print(f"  neck {name}: array {a} via ({vx - BX0:.2f}, {BY0 + H - vy:.2f}) has no neck that fits")
                continue
            b.Add(t)
            t.SetLocked(True)
            run.append(t)
            laid += 1
    return laid, left


def Bf(kx, ky):
    return kx - BX0, H - (ky - BY0)


def band(B, name, net, side, anchors, w, esc, frame, rect=None, quiet=False):
    """The outline a link's zone fills: each anchor's hull and each consecutive pair's (or the rectangle), inside the
    board frame, less the other nets' escape channels -> (layer, SHAPE_POLY_SET), or None. One definition for the
    zones step and for local_links, which keeps other nets' copper out of it (bands())."""
    layer = pcbnew.F_Cu if side == "F" else pcbnew.B_Cu
    if rect:                               # list 13: a rectangle (board frame x0, y0, x1, y1), not the anchors' hulls
        (kx0, ky0), (kx1, ky1) = K(rect[0], rect[3]), K(rect[2], rect[1])
        anchors, shapes = [], [[(kx0, ky0), (kx1, ky0), (kx1, ky1), (kx0, ky1)]]
    else:
        shapes = [B.anchor_pts(a, layer, w) for a in anchors]
    if any(not s for s in shapes):
        if not quiet:
            print(f"  link {name}: via array(s) {[a for a, s in zip(anchors, shapes) if not s]} empty: left out of the link")
        shapes = [s for s in shapes if s]
        if len(shapes) < 2 and not any(isinstance(a, tuple) and isinstance(a[0], str) for a in anchors):
            return None
    out = pcbnew.SHAPE_POLY_SET()
    hl = oct_hull if PS.OCTI else hull
    for s in shapes:
        out.BooleanAdd(poly(hl(s)))
    for s, t in zip(shapes, shapes[1:]):
        out.BooleanAdd(poly(hl(s + t)))
    out.BooleanIntersection(frame)
    for ex0, ey0, ex1, ey1, en, elay in esc:            # signal pins' escape channels stay free (power_pours does too)
        if layer in elay and en != NN.bare(net):
            out.BooleanSubtract(poly([(ex0 - ESC_GAP, ey0 - ESC_GAP), (ex1 + ESC_GAP, ey0 - ESC_GAP),
                                      (ex1 + ESC_GAP, ey1 + ESC_GAP), (ex0 - ESC_GAP, ey1 + ESC_GAP)]))
    out.Simplify()
    return layer, out


def zone_links():
    """The links that get a zone in the zones step: [(index in LINKS, name, net, side, anchors, width, rect or None)]
    (an L6 trunk is its tracks unless it names a zone rectangle)."""
    out = []
    for k, (name, net, side, anchors, w, *opt) in enumerate(LINKS):
        rect = (opt[0] if opt else {}).get("zone")
        if side in TRUNK_LAYERS and not rect:       # list 13: the L6 trunks are their tracks (arrays step), no zone over them
            continue
        out.append((k, name, net, side, anchors, w, rect))
    return out


def arrays_on(B, rec):
    """B.arrays from the arrays step's record: each array's vias still on the board (by position)."""
    at = {(t.GetPosition().x, t.GetPosition().y): t for t in B.b.GetTracks() if t.GetClass() == "PCB_VIA"}
    gone = {}
    for k, pos in rec.items():
        if not isinstance(pos, list):
            continue
        B.arrays[k] = [at[(x, y)] for x, y in pos if (x, y) in at]
        if len(B.arrays[k]) < len(pos):
            gone[k] = len(pos) - len(B.arrays[k])
    return gone


def bands(b):
    """[(layer, bare net, SHAPE_POLY_SET)]: every link zone's outline as the zones step will build it (band()), on board
    b with the arrays step's vias (REC; a via no longer on the board, or a stale record's, is left out). local_links
    keeps the other nets' short links out of them: cs_probe gate B run 15, 2026-11-05, laid before the zones, a PT_CC2
    link across J3's PT_VIN band and a REGN link and via across the charger's VBUS_OWN band cut both bands, and the
    power gate failed 3 paths on vias carrying 1.7-2.1 A against their 1.0-1.5 A limits."""
    if not LINKS:
        return []
    B = Board(b)
    if os.path.exists(REC):
        arrays_on(B, json.load(open(REC)))
    from escapes import escape_boxes
    esc = escape_boxes(b)
    frame = PS.board_ps(EDGE)
    out = []
    for _k, name, net, side, anchors, w, rect in zone_links():
        got = band(B, name, net, side, anchors, w, esc, frame, rect, quiet=True)
        if got and got[1].OutlineCount():
            out.append((got[0], NN.bare(net), got[1]))
    return out


def link_zone(B, name, net, side, anchors, w, prio, esc, frame, rect=None):
    got = band(B, name, net, side, anchors, w, esc, frame, rect)
    if not got:
        return None
    layer, out = got
    zs = []
    for k in range(out.OutlineCount()):
        z = pcbnew.ZONE(B.b)
        z.SetLayer(layer)
        z.SetNet(NN.find(B.b, net))
        z.SetZoneName(f"link:{net}")
        z.SetAssignedPriority(prio)
        z.SetLocalClearance(MM(ZONE_CLR)); z.SetMinThickness(MM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)     # solid: the link zones carry the pins' currents (J20's VBUS 0.87 A
                                                            # and solar 1.31 A a pin; JLC fits J1 and J20 and wave-solders
                                                            # THT parts, list 12 item 17)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline()
        o.AddOutline(out.Outline(k))
        for h in range(out.HoleCount(k)):
            o.AddHole(out.Hole(k, h))
        z.SetLocked(True)
        B.b.Add(z)
        zs.append(z)
    return zs


def refill(path):
    """kicad-cli refill under the project's rules (kio loads the board without them; gnd_pour.refill does the same)."""
    rep = os.path.join(tempfile.mkdtemp(prefix="power_links_"), "refill.json")
    r = subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
                        "-o", rep, path], capture_output=True, text=True)
    if r.returncode != 0 or "Saved board" not in r.stdout + r.stderr:
        raise SystemExit(f"power_links: kicad-cli refill failed: {(r.stdout + r.stderr).strip()[-400:]}")


# vias (net, (role, pad)) whose own vias within 1 mm of that pad grow to the HighCurrent 0.6/0.3 mm where they fit: the
# fan-out's 0.45/0.25 via at the charger's BAT pin carried 1.43 A of its 1.25 A in the first trial
# (net, (role, pad)[, (diameter, drill)]): the default is the HighCurrent 0.6/0.3; the charger BAT pin's via carried 1.62 A
# of 1.50 once the R31/C18 vias grew (it ties the L5 VBAT island to the pin's inner end), so it gets 0.7/0.35 (1.75 A)
# list 10's power gate (VSYS at 5.5 A): C17's (c_sys2) fan-out via, a 0.45/0.2 tie of the L1 SYS zone to the L5 VSYS
# island, carried 1.19 A of its 1.0 A
UPGRADE = list(BC.get("POWER_VIA_UPGRADE", []))   # board.py: (net, (role, pad)[, (diameter, drill)])
# (list 12 item 11: D2.1's solar via is a fixed 0.6/0.3 in placement.PRE_VIAS, with no fan-out via; grown in place
# here, a 0.6 ring came 0.025 mm from D2.1)
# (net, (role, pad)): the fan-out's vias (and their stubs) at that pad are taken off. The charger's BAT pin: its
# fan-out via at the pin's inner end ties the L5 VBAT island to the pin and carried 1.55-1.62 A (0.45/0.25 mm, rule
# 1.25 A; 0.6/0.3 mm, rule 1.5 A); 0.7/0.35 mm does not fit and a second via under U5 cannot keep JLC's 0.5 mm hole to
# hole, so the pin is fed on L1 only, by its 4.3 A link from R31 and C18 (power_gate measures it)
DROP = list(BC.get("POWER_VIA_DROP", []))         # board.py: (net, (role, pad))
# POWER_LINKS_REC: gate A's link trial records its scratch copy's arrays in gateA/link_trial/, not over gate B's record
REC = os.environ.get("POWER_LINKS_REC") or os.path.join(PS.PRJ, "gateB", "power_links.json")


def drop(B):
    b = B.b
    out = []
    for net, (role, num) in DROP:
        p = B.pad(role, num)
        c = p.GetPosition()
        reach = 1.0 + TO(max(p.GetSize(pcbnew.F_Cu).x, p.GetSize(pcbnew.F_Cu).y)) / 2
        vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == net
                and math.hypot(TO(t.GetPosition().x - c.x), TO(t.GetPosition().y - c.y)) <= reach]
        for v in vias:
            vs = pcbnew.SHAPE_SEGMENT(v.GetPosition(), v.GetPosition(), v.GetWidth(pcbnew.F_Cu))
            stubs = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and NN.bare(t.GetNetname()) == net
                     and t.GetEffectiveShape(t.GetLayer()).Collide(vs, 0) and p.IsOnLayer(t.GetLayer())
                     and t.GetEffectiveShape(t.GetLayer()).Collide(p.GetEffectiveShape(t.GetLayer()), 0)]
            q = v.GetPosition()
            out.append(f"{net} via at ({TO(q.x) - BX0:.2f}, {BY0 + H - TO(q.y):.2f}) by {ROLE[role]}.{num} and "
                       f"{len(stubs)} stub(s) taken off")
            for t in stubs:
                b.Delete(t)
            b.Delete(v)
    return out


def upgrade(B):
    b = B.b
    out = []
    for net, (role, num), *size in UPGRADE:
        vd, vh = size[0] if size else (VIA_D, VIA_DRILL)
        p = B.pad(role, num)
        c = p.GetPosition()
        for v in [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and NN.bare(t.GetNetname()) == net]:
            q = v.GetPosition()
            if math.hypot(TO(q.x - c.x), TO(q.y - c.y)) > 1.0 + TO(max(p.GetSize(pcbnew.F_Cu).x, p.GetSize(pcbnew.F_Cu).y)) / 2:
                continue
            if v.GetDrillValue() >= MM(vh):
                continue
            w0, d0 = v.GetWidth(pcbnew.F_Cu), v.GetDrillValue()
            v.SetWidth(MM(vd)); v.SetDrill(MM(vh))
            if PP.exact_violations(b, [v], net, keep=B.keep):
                v.SetWidth(w0); v.SetDrill(d0)
                out.append(f"{net} via at ({TO(q.x) - BX0:.2f}, {BY0 + H - TO(q.y):.2f}) by {ROLE[role]}.{num}: no room for {vd}/{vh}")
            else:
                out.append(f"{net} via at ({TO(q.x) - BX0:.2f}, {BY0 + H - TO(q.y):.2f}) by {ROLE[role]}.{num}: now {vd}/{vh}")
    return out


def main(step):
    path = PS.DST
    b = load_board(path)
    B = Board(b)
    if step == "arrays":
        short = [name for name in ARRAYS if not place_array(B, name)]
        laid = left = nl = nleft = 0
        for name, net, side, anchors, w, *opt in LINKS:
            if side in TRUNK_LAYERS:
                a_, l_, run = trunk_tracks(B, name, net, anchors, w, TRUNK_LAYERS[side])
                laid += a_; left += l_
                n_, m_ = necks(B, name, net, (opt[0] if opt else {}).get("necks", ()), w, run, TRUNK_LAYERS[side])
                nl += n_; nleft += m_
        print(f"power links, trunks: {laid} L6 trunk segments laid as tracks, {nl} array necks" +
              (f"; {left} segment(s) and {nleft} neck(s) do not fit" if left or nleft else ""))
        for ln in YIELDED:
            print(f"  {ln}")
        save_board(path, b)
        os.makedirs(os.path.dirname(REC), exist_ok=True)
        json.dump({k: [[v.GetPosition().x, v.GetPosition().y] for v in vs] for k, vs in B.arrays.items()},
                  open(REC, "w"), indent=1)
        print(f"power links, arrays: {sum(len(v) for v in B.arrays.values())} vias in {len(ARRAYS)} arrays, with leads"
              + (f"; short of vias: {short}" if short else "") + f"; saved {path}")
        if left or nleft:
            raise SystemExit("power_links: an L6 trunk segment or neck does not fit at its width (list 13: no narrowing)")
        return
    for k, n in arrays_on(B, json.load(open(REC))).items():
        print(f"  array {k}: {n} of its vias are gone from the board")
    from escapes import escape_boxes
    esc = escape_boxes(b)
    frame = PS.board_ps(EDGE)
    made = 0
    for k, name, net, side, anchors, w, rect in zone_links():
        zs = link_zone(B, name, net, side, anchors, w, PRIO + len(LINKS) - k, esc, frame, rect)
        if zs:
            made += len(zs)
    for ln in drop(B):
        print("  drop", ln)
    for ln in upgrade(B):
        print("  upgrade", ln)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(path, b)
    refill(path)
    # a link zone left with no fill (wholly under a higher-priority zone of its net, or a piece the clearances eat)
    # carries nothing, and the power gate refuses a net with an unfilled zone (cs_probe gate B): taken off
    b = load_board(path)
    empty = [z for z in b.Zones() if z.GetZoneName().startswith("link:") and
             not any(z.GetFilledPolysList(lay).OutlineCount() for lay in z.GetLayerSet().CuStack())]
    for z in empty:
        bb = z.Outline().BBox()
        print(f"  link zone {z.GetZoneName()} at ({TO(bb.Centre().x) - BX0:.2f}, {BY0 + H - TO(bb.Centre().y):.2f}) "
              f"has no fill: taken off")
        b.Remove(z)
    if empty:
        save_board(path, b)
        refill(path)
    print(f"power links, zones: {made - len(empty)} zones from {len(LINKS)} links; refilled; saved {path}")


def one_zone(want):
    """`power_links.py zone "<link name>"`: lay the zone of one link of board.py on the board as it stands, refill and
    save. For copper a re-opened gate B adds to a board that is already routed (cs_probe 2026-11-17: the power gate's
    tapped-track fix found the BENCH_OUT trunk hot past its vias; its board.py entry got a zone rectangle, and this
    step put that one zone on the gate B board and on the routed board, the rest of the copper untouched). A zone of
    the link's net with the same outline box already there: nothing is done."""
    path = PS.DST
    b = load_board(path)
    B = Board(b)
    got = [e for e in zone_links() if e[1] == want]
    if not got:
        raise SystemExit(f"power_links zone: board.py has no link named {want!r} with a zone "
                         f"(a trunk needs dict(zone=(x0, y0, x1, y1)))")
    k, name, net, side, anchors, w, rect = got[0]
    from escapes import escape_boxes
    made = band(B, name, net, side, anchors, w, escape_boxes(b), PS.board_ps(EDGE), rect)
    if not made:
        raise SystemExit(f"power_links zone: {want!r} has no outline on this board")
    box = made[1].BBox()
    for z in b.Zones():
        zb = z.Outline().BBox()
        if (z.GetZoneName() == f"link:{net}" and z.GetLayer() == made[0] and
                max(abs(zb.GetLeft() - box.GetLeft()), abs(zb.GetRight() - box.GetRight()),
                    abs(zb.GetTop() - box.GetTop()), abs(zb.GetBottom() - box.GetBottom())) < MM(0.01)):
            print(f"power links, zone {want!r}: already on the board; nothing done")
            return
    zs = link_zone(B, name, net, side, anchors, w, PRIO + len(LINKS) - k, escape_boxes(b), PS.board_ps(EDGE), rect)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(path, b)
    refill(path)
    b = load_board(path)
    area = sum(z.GetFilledPolysList(lay).Area() for z in b.Zones() if z.GetZoneName() == f"link:{net}"
               for lay in z.GetLayerSet().CuStack()
               if abs(z.Outline().BBox().GetLeft() - box.GetLeft()) < MM(0.01)
               and abs(z.Outline().BBox().GetTop() - box.GetTop()) < MM(0.01)) / 1e12
    if area <= 0:
        raise SystemExit(f"power_links zone: {want!r} has no fill on this board (the clearances eat it)")
    print(f"power links, zone {want!r}: {len(zs)} zone(s) of {net} laid and locked, {area:.1f} mm2 filled; refilled; "
          f"saved {path}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "zone":
        one_zone(sys.argv[2])
    elif len(sys.argv) != 2 or sys.argv[1] not in ("arrays", "zones"):
        raise SystemExit('usage: power_links.py arrays|zones|zone "<link name>"')
    else:
        main(sys.argv[1])
