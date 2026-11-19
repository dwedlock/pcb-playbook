"""Hand-routed critical copper (locked so Freerouting keeps it): the buck converter power loop."""
import pcbnew

MM = pcbnew.FromMM

# (net, width_mm, [(x, y), ...], optional 'B') - board coordinates, polyline on F.Cu; nothing hand-routed yet
BUCK = []
VIAS = []

# pad-to-pad hand routes computed from real pad positions: (net, width, role, pad A, pad B, standoff mm outside the pad row)
# TPS16630: P_IN (pin 6) must tie to IN (pins 1-3) directly, and NC pins 4/5 sit between them in the row.
HAND = [("VIN_D", 0.2, "u_efuse", "6", "3", 0.5)]


# GND via ties under a package body: (net, width, role, pads, stub length mm). Rev A used one for the BQ25798's ACDRV1/2
# (pins 10, 11, tied to GND); rev B's BQ24133 has no such pins (its 10/11 are TS/TTC).
HAND_VIA = []


# Signal-class links Freerouting dropped once the bench test pads went in (run 27, 2026-09-30), drawn from the run-26 route that
# passed every gate. Kept out of power_copper on purpose: split_planes grows L5 legs toward power_copper vias within 8 mm.
# (net, width, layer, [(x, y), ...]) KiCad mm; the ends must sit on the pads named in SIG_ENDS.
SIG_ROUTES = [
    # INA226 supply group (U4.6, C28, R13 pull-up, TP7) -> the L5 +3V3_H island under the BL5340PA. Rev A ran it east to the 3V3
    # divider top R20.1; rev B's buck sits on that path, so it goes north on L3 between J4's first two pin columns instead.
    ("+3V3_H", 0.25, "F", [(21.82, 56.2), (21.82, 56.0), (22.3, 55.53)]),
    ("+3V3_H", 0.25, "L3", [(22.3, 55.53), (19.64, 52.87), (19.64, 36.4)]),
    # BQ24133 ACSET, OVPSET and BATDRV (U3 pins 17-19): three staggered vias in the pocket between the pins and C17, under the
    # SRP pre-route and above REGN. Freerouting leaves one of the three open on most runs (OVPSET/ACSET with 2.5.0, BATDRV with
    # 2.4.1), so they escape here and the router takes them from L3/L4.
    ("/CHG_ACSET", 0.15, "F", [(43.205, 61.35), (42.3, 61.36)]),
    ("/CHG_OVPSET", 0.15, "F", [(43.205, 61.85), (41.97, 61.85), (41.62, 61.5)]),
    ("/CHG_BATDRV", 0.15, "F", [(43.205, 62.35), (42.3, 62.36)]),
]
SIG_VIAS = [("+3V3_H", 22.3, 55.53), ("+3V3_H", 19.64, 36.4),
            ("/CHG_ACSET", 42.3, 61.36), ("/CHG_OVPSET", 41.62, 61.5), ("/CHG_BATDRV", 42.3, 62.36)]
SIG_ENDS = [(("c_ina", "1"), (21.82, 56.2)),
            (("u_chg", "17"), (43.205, 61.35)), (("u_chg", "18"), (43.205, 61.85)), (("u_chg", "19"), (43.205, 62.35))]


def sig_routes(b):
    """Lay SIG_ROUTES / SIG_VIAS locked. Idempotent (tolerant match). Fails loudly if an end pad moved."""
    from design import ROLE
    from power_copper import Existing, _net, VIA_D, VIA_DRILL
    layer = {"F": pcbnew.F_Cu, "L3": pcbnew.In2_Cu, "L4": pcbnew.In3_Cu, "B": pcbnew.B_Cu}
    for (role, num), (x, y) in SIG_ENDS:
        fp = next(f for f in b.GetFootprints() if f.GetReference() == ROLE[role])
        pad = next(p for p in fp.Pads() if p.GetNumber() == num)
        if not pad.HitTest(pcbnew.VECTOR2I(MM(x), MM(y))):
            raise SystemExit(f"preroute.SIG_ROUTES: {role}.{num} is no longer at ({x}, {y}); redraw the link")
    have = Existing(b)
    n = 0
    for net, w, lk, pts in SIG_ROUTES:
        ni = _net(b, net)
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if have.has_seg(net, layer[lk], (x0, y0), (x1, y1)):
                continue
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0))); t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
            t.SetWidth(MM(w)); t.SetNet(ni); t.SetLayer(layer[lk]); t.SetLocked(True)
            b.Add(t); have.add_seg(net, layer[lk], (x0, y0), (x1, y1)); n += 1
    for net, x, y in SIG_VIAS:
        if have.has_via(net, x, y):
            continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y))); v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL))
        v.SetNet(_net(b, net)); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetLocked(True)
        b.Add(v); have.add_via(net, x, y); n += 1
    print(f"signal pre-routes: {len(SIG_ROUTES)} runs, {len(SIG_VIAS)} vias ({n} items added)")


def hand_via_stubs(b):
    from design import ROLE
    import math
    for net, w, role, pads_, ln in HAND_VIA:
        fp = next(f for f in b.GetFootprints() if f.GetReference() == ROLE[role])
        pads = {q.GetNumber(): q for q in fp.Pads()}
        c0 = fp.GetBoundingBox(False, False).GetCenter()          # package centre
        ends = []
        ni = b.FindNet(net)
        for n in pads_:
            cx, cy = pcbnew.ToMM(pads[n].GetPosition().x), pcbnew.ToMM(pads[n].GetPosition().y)
            dx, dy = pcbnew.ToMM(c0.x) - cx, pcbnew.ToMM(c0.y) - cy
            L = math.hypot(dx, dy)
            ex, ey = cx + dx / L * ln, cy + dy / L * ln
            ends.append((cx, cy, ex, ey))
        mx, my = sum(e[2] for e in ends) / len(ends), sum(e[3] for e in ends) / len(ends)
        exists = any(t.GetClass() == "PCB_VIA" and abs(pcbnew.ToMM(t.GetPosition().x) - mx) < 0.05 and abs(pcbnew.ToMM(t.GetPosition().y) - my) < 0.05
                     for t in b.GetTracks())
        if exists:
            continue
        for cx, cy, ex, ey in ends:
            for (x0, y0), (x1, y1) in (((cx, cy), (ex, ey)), ((ex, ey), (mx, my))):
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0))); t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
                t.SetWidth(MM(w)); t.SetNet(ni); t.SetLayer(pcbnew.F_Cu); t.SetLocked(True)
                b.Add(t)
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(mx), MM(my)))
        v.SetWidth(MM(0.55)); v.SetDrill(MM(0.3)); v.SetNet(ni); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetLocked(True)
        b.Add(v)
    print("hand via stubs:", len(HAND_VIA))


def hand_routes(b):
    """Tracks from pad A out past the row, along it, and back into pad B. Idempotent (skips existing segments)."""
    from design import ROLE
    have = {(t.GetNetname(), round(pcbnew.ToMM(t.GetStart().x), 2), round(pcbnew.ToMM(t.GetStart().y), 2),
             round(pcbnew.ToMM(t.GetEnd().x), 2), round(pcbnew.ToMM(t.GetEnd().y), 2)) for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"}
    for net, w, role, pa, pb, off in HAND:
        fp = next(f for f in b.GetFootprints() if f.GetReference() == ROLE[role])
        pads = {q.GetNumber(): q for q in fp.Pads()}
        ca, cb = pads[pa].GetPosition(), pads[pb].GetPosition()
        xa, ya, xb, yb = (pcbnew.ToMM(v) for v in (ca.x, ca.y, cb.x, cb.y))
        # run just outside the pad row, on the side away from the package centre (works for any footprint rotation)
        c0 = fp.GetBoundingBox(False, False).GetCenter()
        cx0, cy0 = pcbnew.ToMM(c0.x), pcbnew.ToMM(c0.y)
        bbs = [pads[pa].GetBoundingBox(), pads[pb].GetBoundingBox()]
        if abs(xa - xb) < abs(ya - yb):          # vertical pad row: step out in x
            if xa < cx0:
                xl = min(pcbnew.ToMM(q.GetLeft()) for q in bbs) - off
            else:
                xl = max(pcbnew.ToMM(q.GetRight()) for q in bbs) + off
            pts = [(xa, ya), (xl, ya), (xl, yb), (xb, yb)]
        else:                                     # horizontal pad row: step out in y
            if ya < cy0:
                yl = min(pcbnew.ToMM(q.GetTop()) for q in bbs) - off
            else:
                yl = max(pcbnew.ToMM(q.GetBottom()) for q in bbs) + off
            pts = [(xa, ya), (xa, yl), (xb, yl), (xb, yb)]
        ni = b.FindNet(net)
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if (net, round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)) in have:
                continue
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0))); t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
            t.SetWidth(MM(w)); t.SetNet(ni); t.SetLayer(pcbnew.F_Cu); t.SetLocked(True)
            b.Add(t)
    hand_via_stubs(b)
    import battery_path
    battery_path.add_routes(b)
    import power_copper
    power_copper.add(b)
    import test_pads                  # bench test-pad stubs and vias (locked, idempotent)
    test_pads.add(b)
    sig_routes(b)
    print("hand routes:", len(HAND))


def preroute(b, routes=BUCK, vias=VIAS):
    for net, (x, y) in vias:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y))); v.SetWidth(MM(0.55)); v.SetDrill(MM(0.3))
        v.SetNet(b.FindNet(net)); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetLocked(True)
        b.Add(v)
    for net, w, pts, *layer in routes:
        ni = b.FindNet(net)
        assert ni is not None, net
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0))); t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
            t.SetWidth(MM(w)); t.SetNet(ni); t.SetLocked(True)
            t.SetLayer(pcbnew.B_Cu if layer and layer[0] == "B" else pcbnew.F_Cu)
            b.Add(t)
    hand_routes(b)
    print("prerouted segments:", sum(len(r[2]) - 1 for r in routes))


def restore(b, routes=BUCK):
    """Re-add any hand-routed segment the autorouter dropped (it occasionally ignores locks)."""
    have = set()
    for t in b.GetTracks():
        if t.GetClass() == "PCB_TRACK":
            a = (round(pcbnew.ToMM(t.GetStart().x), 2), round(pcbnew.ToMM(t.GetStart().y), 2))
            c = (round(pcbnew.ToMM(t.GetEnd().x), 2), round(pcbnew.ToMM(t.GetEnd().y), 2))
            have |= {(t.GetNetname(), a, c), (t.GetNetname(), c, a)}
    missing = [(net, w, [p0, p1], *layer) for net, w, pts, *layer in routes for p0, p1 in zip(pts, pts[1:])
               if (net, tuple(round(v, 2) for v in p0), tuple(round(v, 2) for v in p1)) not in have]
    if missing:
        preroute(b, missing, vias=[])
    hand_routes(b)
    print("restored pre-route segments:", len(missing))
