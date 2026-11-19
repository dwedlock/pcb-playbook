"""Gate A renders: top and bottom placement, functional-group map, ratsnest (shortest pad-to-pad tree per net).

Writes PNGs into <board>/gateA/. Run with KiCad's Python after gen_pcb.py.
"""
import math
import os
import shutil
import subprocess

import pcbnew
from kio import load_board, save_board

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from design import BOARD
NAME = BOARD["name"]
import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
CLI = toolpaths.kicad_cli()
OUT = os.path.join(PRJ, "gateA")
SKIP = {"GND"}            # ground goes to the L2 plane through vias; drawing it hides everything else


def ratsnest_copy(src, dst):
    b = load_board(src)
    pads = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            n = p.GetNetname()
            if n and not n.startswith("unconnected") and n not in SKIP:
                pads.setdefault(n, []).append(p.GetPosition())
    segs = 0
    for net, pts in pads.items():
        if len(pts) < 2:
            continue
        # Prim's MST on the pad positions
        inn, rest = [pts[0]], pts[1:]
        while rest:
            best = None
            for a in inn:
                for r in rest:
                    d = (a.x - r.x) ** 2 + (a.y - r.y) ** 2
                    if best is None or d < best[0]:
                        best = (d, a, r)
            _, a, r = best
            s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(a); s.SetEnd(r); s.SetLayer(pcbnew.User_2); s.SetWidth(pcbnew.FromMM(0.05))
            b.Add(s)
            inn.append(r); rest.remove(r); segs += 1
    save_board(dst, b)
    return segs


def dump_boxes(src):
    """Part boxes (board frame, mm) per footprint for draw_map.py: group, side, courtyard slabs, reference, value."""
    import json, sys
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    import design, gen_pcb
    b = load_board(src)
    out = []
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        p = design.PARTS.get(ref, {})
        out.append(dict(ref=ref, role=p.get("role", ""), group=p.get("group", ""), value=fp.GetValue(),
                        side="B" if fp.IsFlipped() else "F", boxes=gen_pcb.courtyard_boxes(fp), pads=gen_pcb.pads_box(fp)))
    json.dump(out, open(os.path.join(OUT, "boxes.json"), "w"), indent=0)


def export(board, layers, name, mirror=False):
    pdf = os.path.join(OUT, name + ".pdf")
    cmd = [CLI, "pcb", "export", "pdf", "--layers", ",".join(layers), "--mode-single",
           "-o", pdf, board]
    if mirror:
        cmd.insert(4, "--mirror")
    subprocess.run(cmd, check=True, capture_output=True)
    subprocess.run(["pdftoppm", "-r", "300", "-png", "-singlefile", pdf, os.path.join(OUT, name)], check=True)
    os.remove(pdf)
    return os.path.join(OUT, name + ".png")


def main():
    os.makedirs(OUT, exist_ok=True)
    src = os.path.join(PRJ, f"{NAME}.kicad_pcb")
    dump_boxes(src)
    tmp = os.path.join(OUT, "_ratsnest.kicad_pcb")
    n = ratsnest_copy(src, tmp)
    pro = os.path.join(PRJ, f"{NAME}.kicad_pro")
    shutil.copy(pro, os.path.join(OUT, "_ratsnest.kicad_pro"))
    made = [
        export(src, ["Edge.Cuts", "F.Cu", "F.SilkS", "F.Fab", "F.CrtYd"], "placement_top"),
        export(src, ["Edge.Cuts", "B.Cu", "B.SilkS", "B.Fab", "B.CrtYd"], "placement_bottom", mirror=True),
        export(tmp, ["Edge.Cuts", "F.Fab", "B.Fab", "User.2"], "ratsnest"),
        export(src, ["Edge.Cuts", "F.Fab", "F.CrtYd", "Cmts.User"], "case_and_addons"),   # case inside + click/modem outlines
    ]
    for f in ("_ratsnest.kicad_pcb", "_ratsnest.kicad_pro"):
        try:
            os.remove(os.path.join(OUT, f))
        except OSError:
            pass
    print("ratsnest segments:", n)
    for m in made:
        print("wrote", m)


if __name__ == "__main__":
    main()
