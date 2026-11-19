"""Read-only scan of a board for the gate B tidy-review patterns (docs/02 sections 35 and 38): unlocked or locked
tracks wholly inside a filled zone of their own net (outer layers), same-net tracks running parallel less than 1.2 mm
apart on one layer (a pad patched twice), and joints sharper than 90 degrees (a run overshooting and hooking back).
Prints each hit in KiCad mm with its net, layer and length; GND pad-to-via leads inside the GND pour are expected
(pour-first GND) and listed only as a count. Run with KiCad's python:
    python tidy_scan.py <board.kicad_pcb> [--nets NET1,NET2]"""
import itertools
import math
import sys

import os

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import netnames as NN                                          # noqa: E402

TO = pcbnew.ToMM


def main(path, only=None):
    b = pcbnew.LoadBoard(path)
    seg = [(t, NN.bare(t.GetNetname()), t.GetLayer(), TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x),
            TO(t.GetEnd().y), TO(t.GetWidth())) for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    if only:
        seg = [s for s in seg if s[1] in only]
    name = b.GetLayerName
    fill = {}
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
            if z.IsOnLayer(lay) and z.HasFilledPolysForLayer(lay):
                fill.setdefault((NN.bare(z.GetNetname()), lay), pcbnew.SHAPE_POLY_SET()).BooleanAdd(
                    z.GetFilledPolysList(lay))
    gnd_in = 0
    for t, n, lay, x0, y0, *_ in seg:
        ps = fill.get((n, lay))
        if ps is None:
            continue
        sh = pcbnew.SHAPE_POLY_SET()
        t.TransformShapeToPolygon(sh, lay, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
        sh.BooleanSubtract(ps)
        if TO(TO(sh.Area())) <= 0.0005:
            if n == "GND" and TO(t.GetLength()) < 1.2:
                gnd_in += 1
            else:
                print(f"INSIDE-POUR {n} {name(lay)} ({x0:.2f}, {y0:.2f}) length {TO(t.GetLength()):.2f}")
    print(f"short GND leads inside the GND pour (expected): {gnd_in}")
    ang = lambda s: math.atan2(s[6] - s[4], s[5] - s[3]) % math.pi
    by = {}
    for s in seg:
        by.setdefault((s[1], s[2]), []).append(s)
    for (n, lay), ss in by.items():
        for p, q in itertools.combinations(ss, 2):
            if abs((ang(p) - ang(q) + math.pi / 2) % math.pi - math.pi / 2) > 0.02:
                continue
            ux, uy = math.cos(ang(p)), math.sin(ang(p))
            gap = abs((q[3] - p[3]) * -uy + (q[4] - p[4]) * ux)
            pr = sorted([p[3] * ux + p[4] * uy, p[5] * ux + p[6] * uy])
            qr = sorted([q[3] * ux + q[4] * uy, q[5] * ux + q[6] * uy])
            ov = min(pr[1], qr[1]) - max(pr[0], qr[0])
            if 0.05 <= gap <= 1.2 and ov > 0.4 and gap < (p[7] + q[7]) / 2 + 0.6:
                print(f"PARALLEL {n} {name(lay)} ({p[3]:.2f}, {p[4]:.2f})-({p[5]:.2f}, {p[6]:.2f}) and "
                      f"({q[3]:.2f}, {q[4]:.2f})-({q[5]:.2f}, {q[6]:.2f}): {gap:.2f} mm apart over {ov:.2f} mm")
    ends = {}
    for s in seg:
        for e in ((s[3], s[4]), (s[5], s[6])):
            ends.setdefault((s[1], s[2], round(e[0], 3), round(e[1], 3)), []).append(s)
    for (n, lay, x, y), ss in ends.items():
        if len(ss) != 2:
            continue
        o = [(s[5], s[6]) if (round(s[3], 3), round(s[4], 3)) == (x, y) else (s[3], s[4]) for s in ss]
        v1, v2 = (x - o[0][0], y - o[0][1]), (o[1][0] - x, o[1][1] - y)
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        if l1 < 0.01 or l2 < 0.01:
            continue
        turn = math.degrees(math.acos(max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / l1 / l2))))
        if turn > 91:
            print(f"SHARP {n} {name(lay)} ({x:.2f}, {y:.2f}) turns {turn:.0f} degrees, legs {l1:.2f} and {l2:.2f} mm")


if __name__ == "__main__":
    a = sys.argv[1:]
    nets = set(a[a.index("--nets") + 1].split(",")) if "--nets" in a else None
    main(a[0], nets)
