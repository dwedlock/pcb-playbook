"""Gate B (list 10): power_pours' L1/L6 pours ("pour:NET") fill as several pieces where other nets' copper crosses them,
and a piece that holds no via of its net could only reach the rail through the pads it touches: in the gate B scratch
runs pieces of 3V3_SENS, CC_VDD and 3V3_NFC were left open this way. Each such piece gets one via (0.45/0.2 mm, the
gate B small via) where the piece and the same net's inner-layer fill (its L5 island) both hold the via's whole disc,
checked exactly (power_patch.exact_violations: clearances, holes, no via in a pad, rule areas, cs_io's VE side), nearest
the piece's centre first; then a kicad-cli refill under the board's rules. A piece with no such spot is listed (the
gate B summary then shows the open). cs_core: run_gate_b.sh after the power links' zones, before lock_all. KiCad python.
POUR_TIES_ZONES: the zone names it ties, comma-separated fnmatch patterns (default "pour:*"). The routed recipe
(pcb.py gate_b_routed) passes "*_pour", gnd_pour's ground pours: there a piece is skipped when a track of its net ends
in it too (it is reached that way), and the via is a pad's own ground tie, not stitching (cs_obd trials 10 and 13: a
cap's ground pad walled in by supply copper, with no room for its fan-out via beside the pad).
"""
import fnmatch
import math
import os
import subprocess
import sys
import tempfile

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import pcbnew                                                  # noqa: E402
from kio import load_board, save_board                         # noqa: E402
import netnames as NN                                          # noqa: E402
import power_patch as PP                                       # noqa: E402
import power_stage as PS                                       # noqa: E402
import toolpaths                                               # noqa: E402

import vias                                 # noqa: E402  fit(): no via under the board's VIA_MIN_HOLE
VIA_D, VIA_DRILL = vias.fit(0.45, 0.2)
STEP = 0.1
MM, TO = pcbnew.FromMM, pcbnew.ToMM
OUTER = (pcbnew.F_Cu, pcbnew.B_Cu)


def frame(x, y):
    return round(x - PS.BX0, 2), round(PS.BY0 + PS.H - y, 2)


def disc_inside(ps_list, x, y, r):
    pts = [(x, y)] + [(x + r * math.cos(a * math.pi / 4), y + r * math.sin(a * math.pi / 4)) for a in range(8)]
    return all(ps.Contains(pcbnew.VECTOR2I(MM(px), MM(py))) for ps in ps_list for px, py in pts)


def refill(path):
    rep = os.path.join(tempfile.mkdtemp(prefix="pour_ties_"), "refill.json")
    r = subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
                        "-o", rep, path], capture_output=True, text=True)
    if r.returncode != 0 or "Saved board" not in r.stdout + r.stderr:
        raise SystemExit(f"pour_ties: kicad-cli refill failed: {(r.stdout + r.stderr).strip()[-400:]}")


KEEP = None     # main(): power_patch.keepouts(b), boxes with their allow sets too (list 11 item 21)


def main():
    global KEEP
    b = load_board(PS.DST)
    KEEP = PP.keepouts(b)
    vias = {}
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vias.setdefault(NN.bare(t.GetNetname()), []).append(t.GetPosition())
    inner = {}
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for lay in z.GetLayerSet().Seq():
            if lay not in OUTER and pcbnew.IsCopperLayer(lay) and z.HasFilledPolysForLayer(lay):
                ps = inner.setdefault(NN.bare(z.GetNetname()), pcbnew.SHAPE_POLY_SET())
                ps.BooleanAdd(z.GetFilledPolysList(lay))
    made, failed = [], []
    pats = [p.strip() for p in os.environ.get("POUR_TIES_ZONES", "pour:*").split(",") if p.strip()]
    ends = {}
    for t in b.GetTracks():
        if t.GetClass() == "PCB_TRACK":
            ends.setdefault((NN.bare(t.GetNetname()), t.GetLayer()), []).extend([t.GetStart(), t.GetEnd()])
    for z in list(b.Zones()):
        if z.GetIsRuleArea() or not any(fnmatch.fnmatchcase(z.GetZoneName(), p) for p in pats):
            continue
        tracked = not z.GetZoneName().startswith("pour:")
        net = NN.bare(z.GetNetname())
        lay = z.GetLayer()
        if lay not in OUTER or not z.HasFilledPolysForLayer(lay) or net not in inner:
            continue
        fill = z.GetFilledPolysList(lay)
        if fill.OutlineCount() < 2:
            continue
        under = inner[net]
        for i in range(fill.OutlineCount()):
            piece = pcbnew.SHAPE_POLY_SET()
            piece.AddOutline(fill.Outline(i))
            for h in range(fill.HoleCount(i)):
                piece.AddHole(fill.Hole(i, h))
            if any(piece.Contains(p) for p in vias.get(net, [])):
                continue
            if tracked and any(piece.Contains(p) for p in ends.get((net, lay), [])):
                continue
            bb = piece.BBox()
            x0, y0, x1, y1 = TO(bb.GetLeft()), TO(bb.GetTop()), TO(bb.GetRight()), TO(bb.GetBottom())
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            cands = []
            x = x0
            while x <= x1:
                y = y0
                while y <= y1:
                    if disc_inside((piece, under), x, y, VIA_D / 2 + 0.02):
                        cands.append((math.hypot(x - cx, y - cy), x, y))
                    y += STEP
                x += STEP
            cands.sort()
            done = None
            for _d, x, y in cands:
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
                v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL)); v.SetNet(z.GetNet())
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                b.Add(v)
                if PP.exact_violations(b, [v], net, keep=KEEP):
                    b.Delete(v)
                    continue
                v.SetLocked(True)
                vias.setdefault(net, []).append(v.GetPosition())
                done = (x, y)
                break
            where = frame(cx, cy)
            if done:
                made.append(f"{net} piece at {where}: via at {frame(*done)}")
            else:
                failed.append(f"{net} piece at {where} ({len(cands)} spots over its inner-layer fill, none clear)")
    if made:
        save_board(PS.DST, b)
        refill(PS.DST)
    print(f"pour ties: {len(made)} via(s) tie pour pieces to their inner-layer fill" + (f", {len(failed)} piece(s) without a spot"
                                                                                 if failed else ""))
    for ln in made + failed:
        print("  ", ln)


if __name__ == "__main__":
    main()
