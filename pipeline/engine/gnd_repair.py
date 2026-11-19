"""Routing stage (list 14, cs_io): the gate B GND / VE_GND pours after the signals went through them. The pours' outlines
stay as approved; their fill flows round the new tracks, so pieces can come apart: refill under the project's rules,
add stitching vias where they fit (gnd_pour.stitch), join pieces still apart from each net's largest group
(gnd_pour.join_orphans), refill again. Nets: placement.ROUTE_REPOUR_NETS, and GND on a pour-first board (the planes
recipe runs it after gnd_pour there). Run with KiCad's python (python run.py gnd_repair).

The stitching grid waits until routing fully succeeds (the owner's rule, docs/02 s12; cs_ptz's first routing run put
701 stitching vias on a board with 34 links still open): GND_STITCH=auto (the default) stitches only when no other net
has an open connection, so it runs on the route stage that follows the owner's captured hand-finish; =1 always, =0 never.
Pieces apart are joined either way (connections, not stitching)."""
import json
import os
import re
import subprocess
import sys
import tempfile

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board, save_board                       # noqa: E402
import board_cfg as BC                                        # noqa: E402
import gnd_pour as GP                                         # noqa: E402
import netnames as NN                                         # noqa: E402
import placement as PL                                        # noqa: E402
import power_stage as PS                                      # noqa: E402
import toolpaths                                              # noqa: E402


def open_links(path, skip):
    """Open connections (kicad-cli DRC) on nets other than skip, the pour nets this step repairs."""
    rep = os.path.join(tempfile.mkdtemp(prefix="gnd_repair_"), "drc.json")
    subprocess.run([toolpaths.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-error", "-o", rep, path],
                   capture_output=True, text=True)
    n = 0
    for u in json.load(open(rep, encoding="utf-8")).get("unconnected_items", []):
        m = re.search(r"\[([^\]]*)\]", u["items"][0]["description"])
        n += not (m and NN.bare(m.group(1)) in skip)
    return n


def main():
    path = PS.DST
    GP.refill(path)
    # pour-first GND (board.GND_POUR_FIRST) is a repour net too, as route_fr treats it: gate B drew the L1 / last-layer
    # pours, so the planes recipe's gnd_pour finds them already there and neither stitches nor joins their pieces
    # (cs_probe's routed board, 2026-11-06: 11 GND pour pieces left unconnected)
    nets = [NN.bare(n) for n in getattr(PL, "ROUTE_REPOUR_NETS", ())]
    if BC.get("GND_POUR_FIRST", False) and "GND" not in nets:
        nets.append("GND")
    mode = os.environ.get("GND_STITCH", "auto")
    left = open_links(path, set(nets)) if mode == "auto" else 0
    grid = mode == "1" or (mode == "auto" and not left)
    if not grid:
        why = f"{left} other connection(s) still open: it follows the hand-finish" if left else "GND_STITCH=0"
        print(f"gnd repair: no stitching grid ({why})")
    b = load_board(path)
    outer = (pcbnew.F_Cu, pcbnew.B_Cu)            # list 14: the outer pours (cs_io 4 layers: L2 is the plane they tie to)
    pours = {n: [z for z in b.Zones() if not z.GetIsRuleArea() and NN.bare(z.GetNetname()) == n and z.GetLayer() in outer]
             for n in nets}
    made = {n: (GP.stitch(b, zs, n) if grid else 0) for n, zs in pours.items() if zs}
    save_board(path, b)
    GP.refill(path)
    # small-chip pads whose thermal spokes the routing or the grid blocked go solid before the joins (chip_spokes, IPC
    # check 2; the route end runs it again), so the pour piece round such a pad is joined here: done only at the
    # route end, R194.2 on cs_probe (2026-11-06; an 0402 between two L1 signals) sat on starved spokes through the
    # joins, then went solid into a piece with no via
    import chip_spokes as CS
    CS.main(path)
    b = load_board(path)
    orph = {n: GP.join_orphans(b, n) for n in made}
    save_board(path, b)
    GP.refill(path)
    # a piece with no via spot and no track to the main group: the routing stage's own signal copper in the way is taken
    # up for its via and joined again (gnd_ripup; cs_probe route 22: C49.2 walled in on L1, three L4 signals under it)
    rip = [n for n in made if orph[n][1]]
    if rip and os.environ.get("GND_RIPUP", "1") == "1":
        import gnd_ripup as GR
        res = GR.main(path, tuple(rip))
        GP.refill(path)
        for n, (j, a) in res.items():
            orph[n] = (orph[n][0] + j, a)
    ties = GP.save_ties(load_board(path))
    print("gnd repair: " + ", ".join(f"{n} {made[n]} stitching via(s), {orph[n][0]} piece(s) joined, {orph[n][1]} still apart"
                                    for n in made)
          + (f"; {len(ties)} join via(s) through other nets' islands kept in route/gnd_island_ties.json "
             f"({', '.join('/'.join(t['islands']) + ' at ' + '+'.join(t['pads']) for t in ties)})" if ties else ""))


if __name__ == "__main__":
    main()
