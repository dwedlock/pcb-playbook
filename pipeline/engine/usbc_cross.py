"""Routing stage (list 14, cs_io): the USB-C receptacles' D+ / D- crossovers, laid before the autorouter. A USB-C
16-pin receptacle has D+ on A6 and B6 and D- on A7 and B7, staggered in two rows so each pair straddles the other net.
For each connector in placement.USBC (role): D- joins A7 to B7 straight between the rows on the parts' layer; D+ leaves
A6 by a via outside its row and B6 by a via outside the other row, joined on the far layer under the connector; D- gets
one via beside D+'s below the rows, so from every pin each line reaches the far layer through exactly one via and the
two lines leave the connector side by side (the autorouter takes them on from the two vias below the rows). Widths and
clearances are the nets' class (USB90); every item is checked exactly (power_patch.exact_violations) and the first
candidate set that passes is laid and locked. Run with KiCad's python (cs_io: python run.py usbc_cross)."""
import math
import os
import sys
import board_cfg as BC                     # noqa: E402  the board being built (board_cfg.py)

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import netnames as NN                                         # noqa: E402
import placement as PL                                        # noqa: E402
import power_patch as PP                                      # noqa: E402
from design import ROLE                                       # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PCB = os.path.join(PRJ, f"{BC.NAME}.kicad_pcb")
MM, TO = pcbnew.FromMM, pcbnew.ToMM


def pad(fp, num):
    return next(p for p in fp.Pads() if p.GetNumber() == num)


def track(b, net, a, c, w, layer):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(c[0]), MM(c[1])))
    t.SetWidth(MM(w)); t.SetLayer(layer); t.SetNet(net)
    return t


def via(b, net, p, d, h):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(p[0]), MM(p[1]))); v.SetWidth(MM(d)); v.SetDrill(MM(h)); v.SetNet(net)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    return v


def cross(b, fp, keep, w, vd, vh):
    """Lay one connector's crossover: returns a report line, or raises if no candidate set passes."""
    a6, a7, b6, b7 = (pad(fp, n) for n in ("A6", "A7", "B6", "B7"))
    dp, dn = a6.GetNet(), a7.GetNet()
    layer = pcbnew.F_Cu if a6.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
    far = pcbnew.B_Cu if layer == pcbnew.F_Cu else pcbnew.F_Cu
    c = lambda p: (TO(p.GetPosition().x), TO(p.GetPosition().y))
    pa6, pa7, pb6, pb7 = c(a6), c(a7), c(b6), c(b7)
    # which way is "outside" each row (KiCad y down): row A and row B differ in y
    out_a = 1.0 if pa6[1] > pb6[1] else -1.0                         # +1: row A lies at larger y
    ha = TO(a6.GetBoundingBox().GetHeight()) / 2
    hb = TO(b6.GetBoundingBox().GetHeight()) / 2
    why = {}
    for gap in (0.45, 0.55, 0.65, 0.8, 1.0):                           # via edge from the pad's outer end
        for stagger in (0.0, 0.35, 0.6):
            ya = pa6[1] + out_a * (ha + gap + vd / 2)
            yb = pb6[1] - out_a * (hb + gap + vd / 2)
            v1 = (pa6[0], ya)                                          # D+ via outside row A, over A6
            v2 = (pb6[0], yb)                                          # D+ via outside row B, under B6
            v3 = (pb7[0], yb - out_a * stagger)                        # D- via outside row B, under B7
            if math.hypot(v2[0] - v3[0], v2[1] - v3[1]) < PP.rules()["hole_to_hole"] + vh + PP.MARGIN:
                continue
            items = [track(b, dn, pa7, pb7, w, layer),                 # D-: A7 - B7 between the rows
                     track(b, dp, pa6, v1, w, layer), via(b, dp, v1, vd, vh),
                     track(b, dp, pb6, v2, w, layer), via(b, dp, v2, vd, vh),
                     track(b, dp, v1, v2, w, far),                     # D+: A6's via to B6's via on the far layer
                     track(b, dn, pb7, v3, w, layer), via(b, dn, v3, vd, vh)]
            for it in items:
                b.Add(it)
            bad = []
            for k, it in enumerate(items):
                n = NN.bare(it.GetNetname())
                v = PP.exact_violations(b, [it], n, clearance=lambda o, n=n: PP.clr_to(n, o), keep=keep)
                bad += v
                for x in v[:1]:
                    why[(k, x[:70])] = why.get((k, x[:70]), 0) + 1
            if not bad:
                for it in items:
                    it.SetLocked(True)
                ln = lambda a, z: math.hypot(a[0] - z[0], a[1] - z[1])
                return (f"{fp.GetReference()}: D- A7-B7 {ln(pa7, pb7):.2f} mm on {b.GetLayerName(layer)}, D+ A6/B6 by vias "
                        f"({ln(pa6, v1) + ln(v1, v2) + ln(pb6, v2):.2f} mm with the far-layer link), D- via {ln(pb7, v3):.2f} mm "
                        f"from B7, D+ via {ln(pb6, v2):.2f} mm from B6; gap {gap}, stagger {stagger}")
            for it in items:
                b.Delete(it)
    names = ["D- A7-B7", "D+ A6 stub", "D+ via 1", "D+ B6 stub", "D+ via 2", "D+ far link", "D- B7 stub", "D- via"]
    top = sorted(why.items(), key=lambda kv: -kv[1])[:4]
    # the D- link alone (between the rows, no via) where the D+ vias have no room: the autorouter and the hand-finish
    # list take D+ (and D-'s way out)
    t = track(b, dn, pa7, pb7, w, layer)
    b.Add(t)
    n = NN.bare(t.GetNetname())
    if PP.exact_violations(b, [t], n, clearance=lambda o: PP.clr_to(n, o), keep=keep):
        b.Delete(t)
        lone = "the D- link does not fit either"
    else:
        t.SetLocked(True)
        lone = "D- A7-B7 laid alone"
    return (f"{fp.GetReference()}: NO D+ crossover fits (width {w}, via {vd}/{vh}; " +
            "; ".join(f"{names[k]}: {x} x{n}" for (k, x), n in top) + f"); {lone}: D+ A6-B6 is for hand-finishing")


def main():
    b = load_board(PCB)
    keep = PP.keepouts(b)
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    for role in getattr(PL, "USBC", ()):
        fp = fps[ROLE[role]]
        net = NN.bare(pad(fp, "A6").GetNetname())
        w = max(0.2, PP.class_width(net))
        rules = PL.NETCLASSES.get(PP.net_class(net), {}).get("rules", {})
        vd, vh = rules.get("via_diameter", 0.55), rules.get("via_drill", 0.3)
        print("usbc crossover", cross(b, fp, keep, w, vd, vh))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PCB, b)


if __name__ == "__main__":
    main()
