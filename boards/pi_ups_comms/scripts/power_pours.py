"""High-current copper: wide 'corridor' pours between the heavy pads of each rail (F.Cu and the L3 inner layer).

Freerouting only provides connectivity for these nets (thin tracks, 0.4 mm-pitch QFN pads cannot take wide router tracks). The corridors
below are zones of the same net with a higher priority than the GND pour: the filler keeps clearance to every other net, drops islands,
and leaves solid copper where there is room. Stitching vias tie F.Cu and L3 corridors together.

POURS: net -> (width_mm, [(role, pad), ...]) - the pads are joined by a minimum spanning tree of Manhattan (L-shaped) corridors.
Rev B: the charger, selector and buck nets (VIN_EF, VIN_AC, SYS, BAT, SW1, CHG_L, SW5) carry gate B's locked copper
(power_copper.py), so only the rails whose pads rev B did not move keep a corridor.
"""
import math

import pcbnew
from design import ROLE

MM, TO = pcbnew.FromMM, pcbnew.ToMM
ZONE_NAME = 'PWR_corridor'
POUR_VIA_D = 0.56       # unique diameter so a rerun can find and delete its own vias

POURS = {
    "+12V_RAW": (2.0, [("j_vin", "1"), ("j_vin_tb", "1"), ("f1", "1")]),
    "+12V_F": (2.0, [("f1", "2"), ("q_rev", "1"), ("q_rev", "2"), ("q_rev", "3"), ("c_in1", "1")]),
    "VIN_D": (2.0, [("q_rev", "5"), ("d_tvs", "1"), ("c_in2", "1"), ("u_efuse", "1"), ("u_efuse", "2"), ("u_efuse", "3"), ("u_efuse", "6")]),
    "BATP_CONN": (3.0, [("r_shunt", "1"), ("j_bat", "1")]),
    "+5V_BUCK": (3.0, [("l_buck", "2"), ("c_bout1", "1"), ("c_bout2", "1"), ("q_or", "1"), ("q_or", "2"), ("q_or", "3")]),
    "+5V": (3.0, [("q_or", "5"), ("c_5v1", "1"), ("c_5v2", "1"), ("j_pi", "2"), ("j_pi", "4")]),
}


def pad_center(b, ref, pad):
    # every listed pad must be on the POURS key's net (asserted in add_power_pours)
    for fp in b.GetFootprints():
        if fp.GetReference() == ref:
            for p in fp.Pads():
                if p.GetNumber() == pad:
                    return TO(p.GetPosition().x), TO(p.GetPosition().y)
    raise KeyError((ref, pad))


def mst(points):
    """Prim's algorithm on Manhattan distance; returns edges (i, j)."""
    n = len(points)
    if n < 2:
        return []
    inside, edges = {0}, []
    while len(inside) < n:
        best = None
        for i in inside:
            for j in range(n):
                if j in inside:
                    continue
                d = abs(points[i][0] - points[j][0]) + abs(points[i][1] - points[j][1])
                if best is None or d < best[0]:
                    best = (d, i, j)
        _, i, j = best
        edges.append((i, j))
        inside.add(j)
    return edges


_prio = 10


def rect(b, layer, net, x0, y0, x1, y1, prio):
    global _prio
    prio = _prio
    _prio += 1          # every corridor gets its own priority (KiCad rejects intersecting zones with equal priority)
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    z.SetZoneName(ZONE_NAME)
    z.SetNet(b.FindNet(net))
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(MM(0.2)); z.SetMinThickness(MM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    try:
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)      # drop pour fragments no pad or track touches
    except AttributeError:
        pass
    o = z.Outline(); o.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        o.Append(MM(x), MM(y))
    b.Add(z)


def pour_vias(b, keepouts=(), pitch=2.5, clr=0.3):
    """Stitch the F.Cu and L3 corridors of each net together: vias every `pitch` mm along the corridor centre lines."""
    from fanout import pad_box, seg_dist, VIA_D, VIA_DRILL
    pads = [(p, pad_box(p)) for fp in b.GetFootprints() for p in fp.Pads() if p.IsOnCopperLayer()]
    tracks = [(TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y), TO(t.GetWidth()) / 2, t.GetNetname())
              for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    vias = [(TO(v.GetPosition().x), TO(v.GetPosition().y)) for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]
    r = 0.4
    added = 0
    for net, (width, pads_) in POURS.items():
        if b.FindNet(net) is None:
            continue
        ni = b.FindNet(net)
        pts = [pad_center(b, ROLE[rn], pn) for rn, pn in pads_]
        for i, j in mst(pts):
            (xa, ya), (xb, yb) = pts[i], pts[j]
            legs = [((xa, ya), (xb, ya)), ((xb, ya), (xb, yb))]
            for (x0, y0), (x1, y1) in legs:
                L = math.hypot(x1 - x0, y1 - y0)
                n = max(1, int(L / pitch))
                for k in range(n + 1):
                    x, y = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
                    if any(bx.hit_circle(x, y, r + (0.05 if bx.net == net else clr)) for _, bx in pads):
                        continue
                    if any(seg_dist(x, y, *t[:4]) < r + t[4] + (0.05 if t[5] == net else clr) for t in tracks):
                        continue
                    if any(math.hypot(x - vx, y - vy) < VIA_D + 0.25 for vx, vy in vias):
                        continue
                    if any(kx0 - r < x < kx1 + r and ky0 - r < y < ky1 + r for kx0, ky0, kx1, ky1 in keepouts):
                        continue
                    v = pcbnew.PCB_VIA(b)
                    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
                    v.SetWidth(MM(POUR_VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(ni)
                    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                    b.Add(v)
                    vias.append((x, y)); added += 1
    print("power pour vias:", added)


def add_power_pours(b, layers=(pcbnew.F_Cu,), prio=10):
    n = 0
    global _prio
    _prio = prio
    for net, (width, pads) in POURS.items():
        if b.FindNet(net) is None:
            print("  pours: net missing", net)
            continue
        pts = [pad_center(b, ROLE[r], p) for r, p in pads]
        for r, p in pads:                  # a stale pad number silently pours the wrong net's corridor (round-2 review PWR-9)
            pn = next(q for f in b.GetFootprints() if f.GetReference() == ROLE[r] for q in f.Pads() if q.GetNumber() == p).GetNetname()
            assert pn.lstrip("/") == net.lstrip("/"), f"POURS[{net}] lists {r}.{p}, which is on {pn}"
        for i, j in mst(pts):
            (xa, ya), (xb, yb) = pts[i], pts[j]
            h = width / 2
            for layer in layers:
                # L-shaped corridor: horizontal leg at ya from xa to xb, then vertical leg at xb from ya to yb
                rect(b, layer, net, min(xa, xb) - h, ya - h, max(xa, xb) + h, ya + h, prio)
                rect(b, layer, net, xb - h, min(ya, yb) - h, xb + h, max(ya, yb) + h, prio)
                n += 2
    print("power pour corridors:", n)


def clear_previous(b):
    """Delete corridor zones and pour vias from an earlier run (idempotent finishing step)."""
    zs = [z for z in b.Zones() if z.GetZoneName() == ZONE_NAME]
    vs = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and abs(TO(t.GetWidth(pcbnew.F_Cu)) - POUR_VIA_D) < 1e-6]   # vias need the layer argument (else a modal wx assert blocks headless runs)
    for z in zs:
        b.Delete(z)
    for v in vs:
        b.Delete(v)
    print(f"cleared {len(zs)} corridor zones, {len(vs)} pour vias from a previous run")
