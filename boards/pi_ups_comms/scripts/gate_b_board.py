"""Gate B board for mother_hat rev B: the placed board with every locked pre-route added and the zones filled.

    python gate_b_board.py [out.kicad_pcb]        (default gateB/mother_hat_power.kicad_pcb)

The same copper route.py lays before fan-out and Freerouting (preroute.preroute: hand routes, battery_path, power_copper,
test_pads, the signal pre-routes), so the board the owner approves at gate B is the copper routing must keep
(canon.py --kept). The .kicad_pro and .kicad_dru are copied beside it.
"""
import os
import shutil
import sys

import pcbnew

import paths
import preroute

PCB = os.path.join(paths.PRJ, "mother_hat.kicad_pcb")


def main(out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    b = pcbnew.LoadBoard(PCB)
    preroute.preroute(b)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(out, b)
    stem = out[:-len(".kicad_pcb")]
    for ext in (".kicad_pro", ".kicad_dru"):
        shutil.copy(os.path.join(paths.PRJ, "mother_hat" + ext), stem + ext)
    print("gate B board:", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(paths.PRJ, "gateB", "mother_hat_power.kicad_pcb"))
