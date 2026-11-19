"""Routing stage (list 15): GND vias added after gate B (stitching, fan-out, joins) that pass through another net's power
island on an inner layer (gnd_pour.islands: cs_core's L5 rail islands, the 3V3_AO background excepted) are removed:
each cut a clearance hole in the island's fill (cs_core VSYS to R38: 25.1 mV at gate B, 52.4 mV after routing, limit
50). Gate B's own GND vias stay (the approved copy's, by position), and so do the joins listed in
route/gnd_island_ties.json (gnd_pour.via_tie and gnd_ripup lay a via through an island only for a pour piece that has no
spot clear of one, neck-checked). A removed via that was a pad's only tie to GND is reported by the DRC that follows
(finish_gates). Run with KiCad's python:  python island_vias.py [board.kicad_pcb]"""
import collections
import json
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import gnd_pour as GP                                         # noqa: E402
import board_cfg as BC                                        # noqa: E402  the board being built (board_cfg.py)
import netnames as NN                                         # noqa: E402
import power_stage as PS                                      # noqa: E402

MM = pcbnew.FromMM


def main(path):
    b = load_board(path)
    gb = os.path.join(PS.PRJ, "gateB", f"{BC.NAME}_power.kicad_pcb")
    key = lambda v: (round(v.GetPosition().x / 1000), round(v.GetPosition().y / 1000))
    kept = {key(v) for v in load_board(gb).GetTracks() if v.GetClass() == "PCB_VIA"} if os.path.exists(gb) else set()
    # the joins' own vias through an island (gnd_pour.via_tie / gnd_ripup: a pour piece over an island with no spot
    # clear of it, neck-checked; cs_probe route 22 lost five joins here and left six GND pieces apart)
    tp = os.path.join(PS.PRJ, "route", "gnd_island_ties.json")
    ties = {(round(t["at"][0] * 1000), round(t["at"][1] * 1000)) for t in json.load(open(tp, encoding="utf-8"))} \
        if os.path.exists(tp) else set()
    held = 0
    zones = [z for z in b.Zones() if not z.GetIsRuleArea()
             and NN.bare(z.GetNetname()) not in ("GND", getattr(PS, "BACKGROUND", None))
             and any(l not in (pcbnew.F_Cu, pcbnew.B_Cu) for l in z.GetLayerSet().CuStack())]
    gone = collections.Counter()
    for v in list(b.GetTracks()):
        if v.GetClass() != "PCB_VIA" or NN.bare(v.GetNetname()) != "GND" or key(v) in kept:
            continue
        if key(v) in ties:
            held += 1
            continue
        z = next((z for z in zones if z.Outline().Collide(v.GetPosition(), MM(TO_R(v)))), None)
        if z is not None:
            gone[NN.bare(z.GetNetname())] += 1
            b.Delete(v)
    save_board(path, b)
    GP.refill(path)
    print(f"island vias: removed {sum(gone.values())} routing-stage GND via(s) through inner-layer islands "
          f"({dict(gone)}); gate B's GND vias kept" + (f", and {held} join via(s) listed in route/gnd_island_ties.json"
                                                       if held else ""))


def TO_R(v):
    return pcbnew.ToMM(v.GetWidth(pcbnew.F_Cu)) / 2


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else PS.DST)
