"""Export the copper of the given nets (zones refilled in memory) to JSON for power_check.py. KiCad python.

    <kicad python> power_geom.py <board.kicad_pcb> <out.json> NET[,NET...]
Adapted from the round-2 power review's export_geom.py. Coordinates are KiCad mm (y down).
"""
import json
import sys

import pcbnew

TO = pcbnew.ToMM
CU = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu]
LN = {pcbnew.F_Cu: "F", pcbnew.In1_Cu: "In1", pcbnew.In2_Cu: "In2", pcbnew.In3_Cu: "In3", pcbnew.In4_Cu: "In4", pcbnew.B_Cu: "B"}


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
    b = pcbnew.LoadBoard(board)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    data = {}
    for net in nets:
        d = {"zones": [], "tracks": [], "vias": [], "pads": []}
        for z in b.Zones():
            if z.GetIsRuleArea() or z.GetNetname() != net:
                continue
            for layer in z.GetLayerSet().Seq():
                if layer in LN:
                    d["zones"].append({"name": z.GetZoneName(), "layer": LN[layer], "polys": polys(z.GetFilledPolysList(layer))})
        for t in b.GetTracks():
            if t.GetNetname() != net:
                continue
            if t.GetClass() == "PCB_VIA":
                d["vias"].append({"x": TO(t.GetPosition().x), "y": TO(t.GetPosition().y), "drill": TO(t.GetDrillValue()),
                                  "dia": TO(t.GetWidth(pcbnew.F_Cu)), "top": LN[t.TopLayer()], "bot": LN[t.BottomLayer()],
                                  "flashed": [LN[layer] for layer in CU if t.FlashLayer(layer)]})
            elif t.GetClass() == "PCB_TRACK":
                d["tracks"].append({"layer": LN[t.GetLayer()], "x0": TO(t.GetStart().x), "y0": TO(t.GetStart().y),
                                    "x1": TO(t.GetEnd().x), "y1": TO(t.GetEnd().y), "w": TO(t.GetWidth())})
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.GetNetname() != net:
                    continue
                pl = {}
                for layer in CU:
                    if p.IsOnLayer(layer) and p.FlashLayer(layer):
                        ps = pcbnew.SHAPE_POLY_SET()
                        p.TransformShapeToPolygon(ps, layer, 0, pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
                        pl[LN[layer]] = polys(ps)
                d["pads"].append({"ref": fp.GetReference(), "num": p.GetNumber(), "drill": TO(p.GetDrillSize().x), "layers": pl})
        data[net] = d
    json.dump(data, open(out_path, "w"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3].split(","))
