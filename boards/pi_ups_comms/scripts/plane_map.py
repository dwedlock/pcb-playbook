"""Colour map of the L5 split power plane for review: renders/l5_split_map.png.

    kicad-python plane_map.py [board.kicad_pcb]      (writes a JSON of the filled L5 polygons)
    python plane_map.py --draw                        (pyenv, Pillow: draws the PNG from that JSON)
"""
import json
import os
import sys
import paths

PRJ = paths.PRJ
JSON = os.path.join(PRJ, "renders", "l5_split_map.json")
COLORS = {"GND": (60, 60, 60), "+12V_RAW": (230, 60, 60), "+12V_F": (240, 110, 60), "VIN_D": (245, 150, 60), "VIN_EF": (250, 190, 60),
          "SYS": (70, 170, 240), "BAT": (60, 120, 220), "BATP_CONN": (120, 90, 220), "+5V_BUCK": (80, 200, 120), "+5V": (40, 160, 70),
          "+3V3_H": (200, 80, 200)}


def dump(path):
    import pcbnew
    b = pcbnew.LoadBoard(path)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    polys = []
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetLayer() != pcbnew.In4_Cu:
            continue
        ps = z.GetFilledPolysList(pcbnew.In4_Cu)
        for i in range(ps.OutlineCount()):
            c = ps.COutline(i)
            polys.append(dict(net=z.GetNetname(), prio=z.GetAssignedPriority(),
                              pts=[(pcbnew.ToMM(c.CPoint(k).x), pcbnew.ToMM(c.CPoint(k).y)) for k in range(c.PointCount())],
                              holes=[[(pcbnew.ToMM(h.CPoint(k).x), pcbnew.ToMM(h.CPoint(k).y)) for k in range(h.PointCount())]
                                     for h in (ps.CHole(i, j) for j in range(ps.HoleCount(i)))]))
    bb = b.GetBoardEdgesBoundingBox()
    edge = (pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()))
    json.dump(dict(edge=edge, polys=polys), open(JSON, "w"))
    print("wrote", JSON, len(polys), "polygons")


def draw():
    from PIL import Image, ImageDraw
    d = json.load(open(JSON))
    x0, y0, x1, y1 = d["edge"]
    s = 20.0
    W, H = int((x1 - x0) * s) + 260, int((y1 - y0) * s) + 20
    im = Image.new("RGB", (W, H), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    tr = lambda p: ((p[0] - x0) * s + 10, (p[1] - y0) * s + 10)
    for p in sorted(d["polys"], key=lambda q: q["prio"]):
        dr.polygon([tr(q) for q in p["pts"]], fill=COLORS.get(p["net"], (180, 180, 180)))
        for h in p["holes"]:
            dr.polygon([tr(q) for q in h], fill=(255, 255, 255))
    dr.rectangle([tr((x0, y0)), tr((x1, y1))], outline=(0, 0, 0), width=2)
    lx = int((x1 - x0) * s) + 30
    for i, (n, c) in enumerate(COLORS.items()):
        dr.rectangle([lx, 20 + i * 30, lx + 22, 42 + i * 30], fill=c)
        dr.text((lx + 30, 24 + i * 30), n, fill=(0, 0, 0))
    out = JSON.replace(".json", ".png")
    im.save(out)
    print("wrote", out)


if __name__ == "__main__":
    if "--draw" in sys.argv:
        draw()
    else:
        dump(sys.argv[1] if len(sys.argv) > 1 else os.path.join(PRJ, "mother_hat.kicad_pcb"))
