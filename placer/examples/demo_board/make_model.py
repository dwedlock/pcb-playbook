"""Write model.json for a small made-up board, to try the placer without your own board files.

usage: python examples/demo_board/make_model.py
       python prepare.py --name demo --model examples/demo_board/model.json
       python placer.py --board demo --camera none --bag-folder scans

60 x 40 mm, four plated mounting holes, a 2x5 pin header (what the camera locks onto on a real board), and a few
common parts with real manufacturer part numbers, so a printed label or a phone photo of one scans. It is not a
real circuit.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def rect(cx, cy, w, h):
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]


def turn(x, y, cx, cy, rot):
    """Turn (x, y) about (cx, cy) by rot degrees counter-clockwise seen from the top (y down)."""
    a = math.radians(rot)
    dx, dy = x - cx, y - cy
    return round(cx + dx * math.cos(a) + dy * math.sin(a), 4), round(cy - dx * math.sin(a) + dy * math.cos(a), 4)


def part(ref, value, footprint, x, y, rot, mpn, pads, body, extra=None):
    """pads: [(num, dx, dy, w, h)] relative to the centre at rot 0; body: (w, h) of the part body."""
    out = []
    for num, dx, dy, w, h in pads:
        px, py = turn(x + dx, y + dy, x, y, rot)
        out.append({"num": num, "type": "smd", "shape": "roundrect", "x": px, "y": py, "w": w, "h": h, "rot": rot,
                    "drill": None})
    xs = [p[1] for p in pads] + [-body[0] / 2, body[0] / 2]
    ys = [p[2] for p in pads] + [-body[1] / 2, body[1] / 2]
    cw = max(abs(v) for v in xs) * 2 + max(p[3] for p in pads) + 0.5
    ch = max(abs(v) for v in ys) * 2 + max(p[4] for p in pads) + 0.5

    def box(w, h):
        return [list(turn(px, py, x, y, rot)) for px, py in rect(x, y, w, h)]

    return {"ref": ref, "value": value, "footprint": footprint, "x": x, "y": y, "rot": rot, "side": "top",
            "attrs": ["smd"], "props": {"MPN": mpn, **(extra or {})}, "pads": out,
            "courtyard": [box(cw, ch)], "fab": [box(*body)], "silk": []}


def two_pad(ref, value, fp, x, y, rot, mpn, pitch, pw, ph, body):
    return part(ref, value, fp, x, y, rot, mpn, [("1", -pitch / 2, 0, pw, ph), ("2", pitch / 2, 0, pw, ph)], body)


def soic8(ref, value, x, y, rot, mpn):
    pads = [(str(i + 1), -2.475, -1.905 + 1.27 * i, 1.95, 0.6) for i in range(4)]
    pads += [(str(8 - i), 2.475, -1.905 + 1.27 * i, 1.95, 0.6) for i in range(4)]
    return part(ref, value, "SOIC-8_3.9x4.9mm_P1.27mm", x, y, rot, mpn, pads, (3.9, 4.9))


def sot23(ref, value, x, y, rot, mpn):
    pads = [("1", -0.95, 1.1, 0.6, 0.9), ("2", 0.95, 1.1, 0.6, 0.9), ("3", 0, -1.1, 0.6, 0.9)]
    return part(ref, value, "SOT-23", x, y, rot, mpn, pads, (2.9, 1.3))


def header_2x5(ref, x, y):
    pads = []
    for i in range(5):
        for j, num in ((0, 2 * i + 1), (1, 2 * i + 2)):
            pads.append({"num": str(num), "type": "thru_hole", "shape": "rect" if num == 1 else "circle",
                         "x": round(x + 2.54 * i, 3), "y": round(y + 2.54 * j, 3), "w": 1.7, "h": 1.7, "rot": 0,
                         "drill": 1.0})
    c = rect(x + 5.08, y + 1.27, 13.2, 5.6)
    return {"ref": ref, "value": "2x5 header", "footprint": "PinHeader_2x05_P2.54mm", "x": x + 5.08, "y": y + 1.27,
            "rot": 0, "side": "top", "attrs": ["through_hole"], "props": {"MPN": "TSW-105-07-G-D"}, "pads": pads,
            "courtyard": [c], "fab": [rect(x + 5.08, y + 1.27, 12.7, 5.08)], "silk": []}


def main():
    W, H = 60.0, 40.0
    parts = [header_2x5("J1", 22.3, 4.5)]
    caps = [(10, 14, 0), (10, 20, 0), (16, 30, 90), (44, 14, 0), (50, 22, 90), (44, 32, 0)]
    for i, (x, y, r) in enumerate(caps):
        parts.append(two_pad(f"C{i + 1}", "10uF 25V", "C_0805_2012Metric", x, y, r, "GRM21BR61E106KA73L",
                             1.9, 1.0, 1.45, (2.0, 1.25)))
    res = [(22, 20, 0), (22, 24, 0), (36, 20, 180), (36, 24, 180)]
    for i, (x, y, r) in enumerate(res):
        parts.append(two_pad(f"R{i + 1}", "10k", "R_0603_1608Metric", x, y, r, "RC0603FR-0710KL",
                             1.65, 0.8, 0.95, (1.6, 0.8)))
    parts.append(soic8("U1", "NE555DR", 29, 31, 90, "NE555DR"))
    parts.append(sot23("Q1", "2N7002", 14, 26, 0, "2N7002"))
    parts.append(two_pad("D1", "1N4148W", "D_SOD-123", 46, 26, 180, "1N4148W-7-F", 3.3, 0.9, 1.2, (2.7, 1.6)))
    holes = [{"ref": f"H{i + 1}", "x": x, "y": y, "d": 2.7, "pad_d": 4.3}
             for i, (x, y) in enumerate([(4, 4), (W - 4, 4), (W - 4, H - 4), (4, H - 4)])]
    model = {"source": "examples/demo_board/make_model.py (a made-up board)",
             "outline": [rect(W / 2, H / 2, W, H)], "bbox": [0.0, 0.0, W, H], "holes": holes, "parts": parts}
    path = os.path.join(HERE, "model.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(model, f, indent=1)
    print(f"{path}: {len(parts)} parts, {len(holes)} mounting holes")


if __name__ == "__main__":
    main()
