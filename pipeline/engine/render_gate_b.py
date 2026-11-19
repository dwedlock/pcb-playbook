"""Gate B renders: per-layer copper plots (every copper layer, with the outline) and the filled-zone polygons for
draw_planes.py (colour map per net). Run with KiCad's python on the gate B board (both boards: cs_io through run.py)."""
import json
import os
import subprocess
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from kio import load_board
from design import BOARD

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import toolpaths                              # noqa: E402  (list 9 item 22: tool paths from the environment)
CLI = toolpaths.kicad_cli()
OUT = os.path.join(PRJ, "gateB")
TO = pcbnew.ToMM


def main():
    os.makedirs(OUT, exist_ok=True)
    pcb = os.path.join(PRJ, f"{BOARD['name']}.kicad_pcb")
    b = load_board(pcb)
    zones = []
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        fp = z.GetFilledPolysList(z.GetLayer())
        for i in range(fp.OutlineCount()):
            o = fp.Outline(i)
            pts = [(TO(o.CPoint(k).x), TO(o.CPoint(k).y)) for k in range(o.PointCount())]
            holes = []
            for h in range(fp.HoleCount(i)):
                hh = fp.Hole(i, h)
                holes.append([(TO(hh.CPoint(k).x), TO(hh.CPoint(k).y)) for k in range(hh.PointCount())])
            zones.append(dict(layer=b.GetLayerName(z.GetLayer()), net=z.GetNetname(), pts=pts, holes=holes))
    tracks = [dict(layer=b.GetLayerName(t.GetLayer()), net=t.GetNetname(), w=TO(t.GetWidth(pcbnew.F_Cu) if t.GetClass() == "PCB_VIA" else t.GetWidth()),
                   a=(TO(t.GetStart().x), TO(t.GetStart().y)), b=(TO(t.GetEnd().x), TO(t.GetEnd().y)), via=t.GetClass() == "PCB_VIA")
              for t in b.GetTracks()]
    edge = b.GetBoardEdgesBoundingBox()
    json.dump(dict(zones=zones, tracks=tracks, edge=[TO(edge.GetLeft()), TO(edge.GetTop()), TO(edge.GetRight()), TO(edge.GetBottom())]),
              open(os.path.join(OUT, "copper.json"), "w"))
    # every copper layer, L1 .. Ln (list 9 F: cs_io's two layers too); the bottom one mirrored, as seen from below
    stack = list(b.GetEnabledLayers().CuStack())
    for k, l in enumerate(stack):
        lay, mirror = b.GetStandardLayerName(l), l == pcbnew.B_Cu
        name = f"L{k + 1}_{b.GetLayerName(l).split('_', 1)[-1].lower()}"
        pdf = os.path.join(OUT, name + ".pdf")
        cmd = [CLI, "pcb", "export", "pdf", "--layers", f"Edge.Cuts,{lay}", "--mode-single", "-o", pdf, pcb]
        if mirror:
            cmd.insert(4, "--mirror")
        subprocess.run(cmd, check=True, capture_output=True)
        subprocess.run(["pdftoppm", "-r", "250", "-png", "-singlefile", pdf, os.path.join(OUT, name)], check=True)
        os.remove(pdf)
        print("wrote", name + ".png")


if __name__ == "__main__":
    main()
