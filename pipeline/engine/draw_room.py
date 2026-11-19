"""Gate B routing-room map (list 9 F, playbook docs/08 section 7): for every copper layer, the board area left for the
signals after gate B - not copper (pads, tracks, vias, power zone fills, grown by a 0.15 mm clearance; GND pours give
way to signals and count as room) and not a track keep-out (rule areas, escape lanes). Plane layers are left out.
Reads gateB/routing_room.json (gate_b_report.py), writes gateB/routing_room.png (one panel per layer, free area white,
used dark) and gateB/routing_room.txt (free % per layer). System Python + Pillow."""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(PRJ, "gateB")
RES = 0.1                 # mm per pixel
GROW = 0.15               # mm: clearance round copper


def main():
    d = json.load(open(os.path.join(OUT, "routing_room.json"), encoding="utf-8"))
    W, H = d["board"]
    w, h = int(W / RES) + 1, int(H / RES) + 1
    g = int(round(GROW / RES))

    def px(p):
        return [(x / RES, (H - y) / RES) for x, y in p]
    panels, lines = [], []
    for name, polys in d["layers"].items():
        im = Image.new("L", (w, h), 255)
        dr = ImageDraw.Draw(im)
        for p in polys:
            if len(p) >= 3:
                dr.polygon(px(p), fill=0, outline=0, width=2 * g + 1)
        for (x0, y0), (x1, y1), lays, kind in d["keepouts"]:
            if name in lays:
                dr.rectangle([min(x0, x1) / RES, (H - max(y0, y1)) / RES, max(x0, x1) / RES, (H - min(y0, y1)) / RES], fill=90)
        free = im.histogram()[255] / (w * h)
        lines.append(f"{name:28} {100 * free:5.1f} % free")
        panels.append((name, im))
    cols = 2
    rows = (len(panels) + cols - 1) // cols
    sheet = Image.new("L", (cols * (w + 20), rows * (h + 60)), 255)
    dr = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 28)
    except OSError:
        font = ImageFont.load_default()
    for k, (name, im) in enumerate(panels):
        x, y = (k % cols) * (w + 20), (k // cols) * (h + 60)
        dr.text((x + 10, y + 10), f"{name}: {lines[k].split()[-3]} % free", fill=0, font=font)
        sheet.paste(im, (x, y + 50))
        dr.rectangle([x, y + 50, x + w - 1, y + 50 + h - 1], outline=0, width=2)
    sheet.save(os.path.join(OUT, "routing_room.png"))
    open(os.path.join(OUT, "routing_room.txt"), "w", encoding="utf-8", newline="\n").write(
        f"routing room after gate B (copper grown by {GROW} mm, track keep-outs counted as used; {RES} mm raster)\n"
        + "\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    sys.exit(main())
