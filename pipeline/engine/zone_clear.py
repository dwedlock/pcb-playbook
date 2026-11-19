"""Routing stage (list 15): copper the routing stage laid where it must not be, taken out so route_finish can lay those
links again around it (the routing stage's own copper only; gate B's approved copper is never touched):
  - tracks and vias of other nets on a power net's gate B fill on an outer layer (gate B's L1/L6 link zones and pours:
    cs_core's VSYS links had 22 signal segments through them, and VSYS's drop to R38 went 25.1 -> 52.4 mV, limit 50);
  - tracks and vias inside a placement keep-out box (power_patch.keepouts, kind 'box') of a net the box does not allow
    (cs_core's I2C_SDA through a box, keepout_check).
Routing-stage copper = not in the frozen gate B copy (by geometry). Writes nothing else; route_finish and dangling.py
follow. Run with KiCad's python:  python zone_clear.py [board.kicad_pcb]"""
import collections
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import board_cfg as BC                                        # noqa: E402  the board being built (board_cfg.py)
import netnames as NN                                         # noqa: E402
import power_patch as PP                                      # noqa: E402
import power_stage as PS                                      # noqa: E402

MM, TO = pcbnew.FromMM, pcbnew.ToMM
CLR = 0.2           # mm: the zone's clearance band (the power classes' clearance)


def key(t):
    if t.GetClass() == "PCB_VIA":
        return ("v", t.GetPosition().x, t.GetPosition().y, t.GetNetname())
    return ("t", t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetLayer(), t.GetNetname())


def power_zones(b):
    """Outer-layer zones of nets other than the grounds (the power links and pours): GND and board.py GROUND_NETS (a
    second, isolated ground such as cs_io's VE_GND)."""
    grounds = {"GND"} | set(BC.get("GROUND_NETS", ()))
    out = []
    for z in b.Zones():
        n = NN.bare(z.GetNetname())
        if z.GetIsRuleArea() or not n or n in grounds:
            continue
        for l in (pcbnew.F_Cu, pcbnew.B_Cu):
            if z.IsOnLayer(l):
                out.append((l, n, z))
    return out


def main(path):
    b = load_board(path)
    gb = os.path.join(PS.PRJ, "gateB", f"{BC.NAME}_power.kicad_pcb")
    gbb = load_board(gb)
    approved = {key(t) for t in gbb.GetTracks()}
    mine = [t for t in b.GetTracks() if key(t) not in approved]
    # the approved copy's zones, tested by their gate B fill: an outline can take in a field of other nets' pads
    # (cs_obd's L6 5V pours: 27 and 22 signal pads inside), and copper there reaching those pads took no approved copper
    zones = power_zones(gbb)
    boxes = [k for k in PP.keepouts(b) if k[-1] == "box"]
    pad_net = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            pad_net[(fp.GetReference(), p.GetNumber())] = NN.bare(p.GetNetname())
    box_nets = [{pad_net.get(a) for a in k[7]} for k in boxes]       # each box's allowed nets, once
    gone = collections.Counter()
    for t in mine:
        n = NN.bare(t.GetNetname())
        via = t.GetClass() == "PCB_VIA"
        sh = (pcbnew.SHAPE_SEGMENT(t.GetPosition(), t.GetPosition(), t.GetWidth(pcbnew.F_Cu)) if via
              else pcbnew.SHAPE_SEGMENT(t.GetStart(), t.GetEnd(), t.GetWidth()))
        why = None
        for l, zn, z in zones:
            if zn != n and (via or t.GetLayer() == l) and z.GetFilledPolysList(l).Collide(sh, MM(CLR)):
                why = f"in {zn} zone"
                break
        if why is None:
            x, y = (TO(t.GetPosition().x), TO(t.GetPosition().y)) if via else (TO(t.GetStart().x), TO(t.GetStart().y))
            for (x0, y0, x1, y1, lays, no_tr, no_via, allow, kind), ok_nets in zip(boxes, box_nets):
                if allow and n in ok_nets:
                    continue
                if via and not no_via or not via and (not no_tr or t.GetLayer() not in lays):
                    continue
                if via:
                    hit = x0 <= x <= x1 and y0 <= y <= y1
                else:
                    hit = PP._seg_rect(TO(t.GetStart().x), TO(t.GetStart().y), TO(t.GetEnd().x), TO(t.GetEnd().y),
                                       x0, y0, x1, y1) < TO(t.GetWidth()) / 2
                if hit:
                    why = "in a keep-out box"
                    break
        if why:
            gone[(n, why)] += 1
            b.Delete(t)
    save_board(path, b)
    print(f"zone clear: removed {sum(gone.values())} routing-stage item(s): "
          + ", ".join(f"{n} {c} ({w})" for (n, w), c in sorted(gone.items())) if gone else "zone clear: nothing to remove")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else PS.DST)
