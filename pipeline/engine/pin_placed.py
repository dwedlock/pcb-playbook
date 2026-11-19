"""Hold an approved placement while a gate A re-open moves a few parts (KiCad's Python).

Writes scripts/pinned_<tag>.json: every auto-placed part (a role not in placement.PLACE) at its spot on the frozen gate
A copy, board frame {role: [x, y, rot, side]}. placement.py loads it as PINNED; gen_pcb places PINNED parts before the
auto-placer, so a rerun keeps them where the owner approved them. The parts the re-open moves are popped from PINNED
(or given PLACE rows) in placement.py, and render_moves.py shows the owner exactly those.

    PCB_PROJECT=<board dir> python run.py pin_placed [--tag revA] [--from <frozen.kicad_pcb>]

Run it from the approved copy before changing placement.py (the frozen file on disk is the approved one until a
REOPEN_GATE_A run rewrites it; placement_diff.py reads the approved copy from git)."""
import argparse
import json
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)
from design import BOARD, ROLE                 # noqa: E402
import placement as PL                         # noqa: E402

PRJ = os.environ.get("PCB_PROJECT", os.getcwd())
BX0, BY0 = 20.0, 20.0                          # gen_pcb's board origin on the KiCad page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="revA")
    ap.add_argument("--from", dest="src", default=os.path.join(PRJ, "gateA", f"{BOARD['name']}_placement.kicad_pcb"))
    a = ap.parse_args()
    inv = {v: k for k, v in ROLE.items()}
    b = pcbnew.LoadBoard(a.src)
    out = {}
    for fp in b.GetFootprints():
        role = inv.get(fp.GetReference())
        if not role or role in PL.PLACE:
            continue
        x = pcbnew.ToMM(fp.GetPosition().x) - BX0
        y = PL.H - (pcbnew.ToMM(fp.GetPosition().y) - BY0)
        out[role] = [round(x, 6), round(y, 6), round(fp.GetOrientationDegrees() % 360, 6), "B" if fp.IsFlipped() else "F"]
    dst = os.path.join(PRJ, "scripts", f"pinned_{a.tag}.json")
    with open(dst, "w") as f:
        json.dump(dict(sorted(out.items())), f, indent=0)
        f.write("\n")
    print(f"pin_placed: {len(out)} auto-placed parts from {os.path.relpath(a.src, PRJ)} -> {os.path.relpath(dst, PRJ)}")


if __name__ == "__main__":
    main()
