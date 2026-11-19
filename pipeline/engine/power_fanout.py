"""Plane connections after signal routing (routing order: signals first, then power; see run_route.sh): a stub + via
from every SMD GND pad into the GND plane and from every rail pad into its L5 island, placed by fanout2 in the space the
routed signals leave (routed tracks are obstacles; rule areas and escape lanes kept clear). On a 2-layer board (cs_io:
python run.py power_fanout) there are no islands: the GND pads get their vias to the B.Cu GND pour (gnd_pour.py).
Run with KiCad's python on the routed board; power_patch.py, power_join.py and power_pours.py then finish what fan-out
could not."""
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board
import netnames as NN  # '/NAME' vs 'NAME' (list 4 item 6)
import fanout2
import placement as PL
import power_patch as PP
import power_stage as PS


def main():
    b = load_board(PS.DST)
    planes = {l for l in (PS.ST["power"], *PS.ST.get("rail_planes", {})) if l is not None}
    regions = {}
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.GetLayer() in planes and NN.bare(z.GetNetname()) != "GND":
            regions.setdefault(NN.bare(z.GetNetname()), []).append(z.Outline())
    # every rail in the net-class lists must be on the board, and every rail island must be a known rail
    NN.require(b, set(regions), "rail island")
    NN.require(b, {n for c in ("HighCurrent", "Power") for n in PL.NETCLASSES.get(c, {}).get("nets", [])}, "power net")
    fanout2.fanout(b, keepouts=PP.keepouts(b), regions=regions,
                   inside=lambda kx, ky: PS.inside_board(*PS.Bf(kx, ky), 0.6))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    save_board(PS.DST, b)
    print("saved", PS.DST)


if __name__ == "__main__":
    main()
