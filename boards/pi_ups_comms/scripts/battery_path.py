"""Battery current path and INA226 Kelvin sense, laid out deliberately (the autorouter left them open or thin).

Pack current (up to 6 A) runs J2 pin 1 -> BATP_CONN -> R14 (5 mOhm) -> BAT. On rev A BAT went straight to the BQ25798 BAT
pins; on rev B it goes to the charger's sense resistor R45 and the battery FET Q4, and power_copper draws that link (gate B).
This module keeps:
  - the Kelvin pair: ISNS_N (R14 pad 2, pack side) -> INA226 IN- (pin 9) and VBUS (pin 8), ISNS_P (R14 pad 3, charger side)
    -> IN+ (pin 10), on F.Cu, locked before autorouting so no pour or router can tap it,
  - INA226 GND pin 7 (boxed in by the sense lanes) tied to a via under the package.
Everything is computed from the placed pads (KiCad mm, y down); gen_pcb adds the zones, preroute adds tracks and vias.
"""
import pcbnew

MM, TO = pcbnew.FromMM, pcbnew.ToMM
VIA_D, VIA_DRILL = 0.55, 0.3
L4 = pcbnew.In3_Cu


def _net(b, name):
    """Power nets are global ('BAT'); schematic-local nets carry the sheet prefix ('/ISNS_N')."""
    return b.FindNet(name) or b.FindNet("/" + name)


def _fp(b, role):
    from design import ROLE
    return next(f for f in b.GetFootprints() if f.GetReference() == ROLE[role])


def _pads(fp):
    return {p.GetNumber(): p for p in fp.Pads()}


def _c(p):
    """Centre of the pad's bounding box (custom pads report their anchor as the position)."""
    bb = p.GetBoundingBox()
    return TO(bb.GetCenter().x), TO(bb.GetCenter().y)


def _bb(p):
    bb = p.GetBoundingBox()
    return TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())


def geometry(b):
    r14, u4 = _pads(_fp(b, "r_shunt")), _pads(_fp(b, "u_ina"))
    u4pos = _fp(b, "u_ina").GetPosition()
    g = {"tracks": [], "vias": []}          # tracks: (net, width, [(x, y), ...]); vias: (net, x, y)

    # ---- Kelvin pair (F.Cu): lanes beside the INA226's right-hand pins, crossing-free because IN+ senses the charger side
    x2, y2 = _c(r14["2"]); x3, y3 = _c(r14["3"])
    y_top = min(_bb(r14["1"])[1], _bb(r14["4"])[1])
    yN, yP = y_top - 0.34, y_top - 0.76
    xi = _bb(u4["9"])[2] + 0.25
    xo = xi + 0.35
    (x8, y8), (x9, y9), (x10, y10) = _c(u4["8"]), _c(u4["9"]), _c(u4["10"])
    assert y10 < y9 < y8 and xo < x2 < x3, "Kelvin pre-route assumes U4 at rot 0 left of R14's sense pads"
    g["tracks"] += [("ISNS_N", 0.15, [(x2, y2), (x2, yN), (xi, yN), (xi, y9), (x9, y9)]),
                    ("ISNS_N", 0.15, [(xi, y8), (x8, y8)]),
                    ("ISNS_P", 0.15, [(x3, y3), (x3, yP), (xo, yP), (xo, y10), (x10, y10)])]
    # INA226 GND pin 7: stub under the package to a via
    x7, y7 = _c(u4["7"])
    gx = TO(u4pos.x) + 0.45
    g["tracks"].append(("GND", 0.2, [(x7, y7), (gx, y7)]))
    g["vias"].append(("GND", gx, y7))

    # BATP_CONN (J2 -> R14 pad 1) and BAT (R14 pad 4 -> charger) are drawn by power_copper.py on F.Cu.
    g["zones"] = []
    return g


def placer_boxes(b, to_hat, margin=0.3):
    """Rectangles (HAT frame) around every pre-route track and via, for the auto-placer's keep-out list."""
    g = geometry(b)
    out = []
    for net, w, pts in g["tracks"]:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            m = w / 2 + margin
            out.append((min(x0, x1) - m, min(y0, y1) - m, max(x0, x1) + m, max(y0, y1) + m))
    for net, x, y in g["vias"]:
        m = VIA_D / 2 + margin
        out.append((x - m, y - m, x + m, y + m))
    boxes = []
    for x0, y0, x1, y1 in out:
        (ax, ay), (bx_, by) = to_hat(x0, y1), to_hat(x1, y0)
        boxes.append((ax, ay, bx_, by))
    return boxes


def add_zones(b):
    for i, (net, pts) in enumerate(geometry(b)["zones"]):
        z = pcbnew.ZONE(b)
        z.SetLayer(L4); z.SetNet(_net(b, net)); z.SetAssignedPriority(50 + i)
        z.SetLocalClearance(MM(0.2)); z.SetMinThickness(MM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetZoneName(f"L4_{net}_path")
        o = z.Outline(); o.NewOutline()
        for x, y in pts:
            o.Append(MM(x), MM(y))
        b.Add(z)
    if geometry(b)["zones"]:
        print("battery path: L4 pours added")


def add_routes(b):
    """Locked tracks and vias. Idempotent: skips segments and vias that already exist."""
    from power_copper import Existing      # tolerant match: rounding 0.01 mm doubled items after the Freerouting import
    g = geometry(b)
    have = Existing(b)
    n = 0
    for net, w, pts in g["tracks"]:
        ni = _net(b, net)
        assert ni is not None, net
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if (abs(x0 - x1) < 1e-6 and abs(y0 - y1) < 1e-6) or have.has_seg(net, pcbnew.F_Cu, (x0, y0), (x1, y1)):
                continue
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0))); t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
            t.SetWidth(MM(w)); t.SetNet(ni); t.SetLayer(pcbnew.F_Cu); t.SetLocked(True)
            b.Add(t); have.add_seg(net, pcbnew.F_Cu, (x0, y0), (x1, y1)); n += 1
    for net, x, y in g["vias"]:
        if have.has_via(net, x, y):
            continue
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y))); v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL))
        v.SetNet(_net(b, net)); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetLocked(True)
        b.Add(v); n += 1
    print("battery path / Kelvin pre-route items added:", n)
