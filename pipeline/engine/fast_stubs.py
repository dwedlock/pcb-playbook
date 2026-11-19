"""Fast nets stay off the bottom layer (route_fr NOT_BOTTOM: on the 8-layer stack L8 references the L7 rail islands and
their gaps; on cs_io's 2 layers B.Cu is the GND pour and jumpers). A fast net's pad on a bottom-side part (series/pull
resistors) still sits on the bottom layer, so it gets a short stub + via (fanout2, routed copper, pads, rule areas and
escape lanes as obstacles) before the router runs; the router then reaches it from another layer. Run with KiCad's python
after route_scripted.py (cs_io: python run.py fast_stubs)."""
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board
import fanout2
import netnames as NN
import placement as PL
import power_patch as PP
import power_stage as PS
import vias                                 # the signal via (the owner 2026-10-17)


def main():
    b = load_board(PS.DST)
    fast = set(PL.NETCLASSES.get("HighSpeed", {}).get("nets", [])) | set(PL.NETCLASSES.get("USB90", {}).get("nets", []))
    pads = {f"{fp.GetReference()}.{p.GetNumber()}": p.GetNetname() for fp in b.GetFootprints() if fp.IsFlipped()
            for p in fp.Pads() if NN.bare(p.GetNetname()) in fast}
    nets = set(pads.values())
    outline = PS.board_ps(0.6)
    regions = {n: [outline] for n in nets}                      # a via may land anywhere on the board
    # rule areas (board + footprints) and the escape lanes (list 7 item 10.6; was the antenna boxes only)
    fanout2.VIA_D, fanout2.VIA_DRILL = vias.signal_via()      # signal stubs: the board's signal via, not the DC via
    fanout2.fanout(b, keepouts=PP.keepouts(b), regions=regions,
                   inside=lambda kx, ky: PS.inside_board(*PS.Bf(kx, ky), 0.6), only=set(pads))
    save_board(PS.DST, b)
    print(f"fast stubs for bottom pads of {sorted(NN.bare(n) for n in nets)}")


if __name__ == "__main__":
    main()
