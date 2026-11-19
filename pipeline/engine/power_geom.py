"""Export the copper of the given nets to JSON for power_gate.py. KiCad python.

    <kicad python> power_geom.py <board.kicad_pcb> <out.json> NET[,NET...]
Ported from pcb-ai-playbook reference/scripts/power_geom.py (the round-2 power review's export_geom.py); loads the board
through kio (pcbnew.LoadBoard needs the GUI under KiCad 10's python). Coordinates are KiCad mm (y down). Pads are
written with their Role field so power_gate.py names them by role.
Zone fills are the ones stored in the board (list 10: the gate B scripts end with a kicad-cli refill under the board's
rules; KiCad's python filler, used here before, loads no .kicad_dru and fills with other clearances). A copper zone of
an exported net with no fill on a layer is listed under "unfilled" (power_gate.py fails on it)."""
import json
import os
import sys

import pcbnew

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import kio                                      # noqa: E402
import netnames as NN                           # noqa: E402

TO = pcbnew.ToMM


def polys(ps):
    res = []
    for i in range(ps.OutlineCount()):
        o = ps.COutline(i)
        outline = [(TO(o.CPoint(k).x), TO(o.CPoint(k).y)) for k in range(o.PointCount())]
        holes = []
        for hh_i in range(ps.HoleCount(i)):
            hh = ps.CHole(i, hh_i)
            holes.append([(TO(hh.CPoint(k).x), TO(hh.CPoint(k).y)) for k in range(hh.PointCount())])
        res.append({"outline": outline, "holes": holes})
    return res


def main(board, out_path, nets):
    b = kio.load_board(board)
    cu = list(b.GetEnabledLayers().CuStack())
    ln = {l: b.GetLayerName(l) for l in cu}
    data = {"layers": [ln[l] for l in cu], "unfilled": []}
    for net in nets:
        d = {"zones": [], "tracks": [], "vias": [], "pads": []}
        for z in b.Zones():
            if z.GetIsRuleArea() or NN.bare(z.GetNetname()) != net:
                continue
            for layer in z.GetLayerSet().Seq():
                if layer in ln:
                    ps = polys(z.GetFilledPolysList(layer)) if z.HasFilledPolysForLayer(layer) else []
                    if not ps:
                        data["unfilled"].append(f"{net} {z.GetZoneName() or '(unnamed)'} on {ln[layer]}")
                    d["zones"].append({"name": z.GetZoneName(), "layer": ln[layer], "polys": ps})
        for t in b.GetTracks():
            if NN.bare(t.GetNetname()) != net:
                continue
            if t.GetClass() == "PCB_VIA":
                d["vias"].append({"x": TO(t.GetPosition().x), "y": TO(t.GetPosition().y), "drill": TO(t.GetDrillValue()),
                                  "dia": TO(t.GetWidth(pcbnew.F_Cu)), "top": ln[t.TopLayer()], "bot": ln[t.BottomLayer()],
                                  "flashed": [ln[layer] for layer in cu if t.FlashLayer(layer)]})
            elif t.GetClass() == "PCB_TRACK":
                d["tracks"].append({"layer": ln[t.GetLayer()], "x0": TO(t.GetStart().x), "y0": TO(t.GetStart().y),
                                    "x1": TO(t.GetEnd().x), "y1": TO(t.GetEnd().y), "w": TO(t.GetWidth())})
        for fp in b.GetFootprints():
            role = next((f.GetText() for f in fp.GetFields() if f.GetName() == "Role"), fp.GetReference())
            for p in fp.Pads():
                if NN.bare(p.GetNetname()) != net:
                    continue
                pl = {}
                for layer in cu:
                    if p.IsOnLayer(layer) and p.FlashLayer(layer):
                        ps = pcbnew.SHAPE_POLY_SET()
                        p.TransformShapeToPolygon(ps, layer, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
                        pl[ln[layer]] = polys(ps)
                d["pads"].append({"ref": fp.GetReference(), "role": role, "num": p.GetNumber(),
                                  "drill": TO(p.GetDrillSize().x), "layers": pl})
        data[net] = d
    json.dump(data, open(out_path, "w"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3].split(","))
