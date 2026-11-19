"""Gate A group map: every footprint's courtyard filled in its functional group's colour, top and bottom side next to
each other, with keep-outs and the board outline. Reads gateA/boxes.json (written by render_gate_a.py). System Python
with Pillow."""
import colorsys
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import placement as PL

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(PRJ, "gateA")
S = 14.0           # px per mm
M = 40             # margin px


def font(n):
    for f in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, n)
        except OSError:
            pass
    return ImageFont.load_default()


def main():
    parts = json.load(open(os.path.join(OUT, "boxes.json")))
    groups = sorted({p["group"] for p in parts})
    col = {g: tuple(int(255 * c) for c in colorsys.hsv_to_rgb(i / len(groups), 0.45, 0.95)) for i, g in enumerate(groups)}
    W, H = PL.W, PL.H
    pw = int(W * S) + 2 * M
    img = Image.new("RGB", (pw * 2 + 360, int(H * S) + 2 * M + 60), "white")
    d = ImageDraw.Draw(img)
    f_small, f_mid, f_big = font(11), font(16), font(22)

    def px(x, y, off):
        return off + M + x * S, M + 40 + (H - y) * S

    for k, side in enumerate(("F", "B")):
        off = k * pw
        d.text((off + M, 8), "TOP side" if side == "F" else "BOTTOM side (seen from the top, not mirrored)", fill="black", font=f_big)
        d.rounded_rectangle([px(0, H, off), px(W, 0, off)], radius=PL.RCORNER * S, outline="black", width=3)
        for x0, y0, x1, y1 in getattr(PL, "CUTOUTS", []):      # no board there (cs_obd: shell neck and screw slots)
            d.rectangle([px(x0, y1, off), px(x1, y0, off)], fill=(200, 200, 200), outline="black", width=1)
        for x0, y0, x1, y1, s, tag, *_ in PL.KEEPOUT_BOXES:
            if s in (side, "both"):
                d.rectangle([px(max(x0, 0), min(y1, H), off), px(min(x1, W), max(y0, 0), off)], outline=(220, 0, 0), width=2)
        gbox = {}
        for p in parts:
            if p["side"] != side and not (p["ref"].startswith(("J", "H")) and side == "B" and False):
                continue
            c = col[p["group"]]
            for x0, y0, x1, y1 in p["boxes"]:
                x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
                if x1 > x0 and y1 > y0:
                    d.rectangle([px(x0, y1, off), px(x1, y0, off)], fill=c, outline=(90, 90, 90))
            bx = p["pads"]
            g = gbox.setdefault(p["group"], [1e9, 1e9, -1e9, -1e9])
            g[0], g[1], g[2], g[3] = min(g[0], bx[0]), min(g[1], bx[1]), max(g[2], bx[2]), max(g[3], bx[3])
            big = p["ref"][0] in "UJ" or p["ref"].startswith(("SW", "Q", "K", "Y"))
            if big:
                cx, cy = px((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2, off)
                d.text((cx, cy), p["ref"], fill="black", font=f_small, anchor="mm")
        for g in gbox:      # label each group once, on its largest part on this side
            mine = [p for p in parts if p["group"] == g and p["side"] == side]
            if not mine:
                continue
            big = max(mine, key=lambda p: (p["pads"][2] - p["pads"][0]) * (p["pads"][3] - p["pads"][1]))
            bx = big["pads"]
            cx, cy = px((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2, off)
            d.text((cx, cy + 14), g, fill=(0, 0, 0), font=f_mid, anchor="mm", stroke_width=3, stroke_fill="white")
    # legend
    lx = 2 * pw + 10
    d.text((lx, 8), "Functional groups", fill="black", font=f_big)
    for i, g in enumerate(groups):
        y = 50 + i * 26
        d.rectangle([lx, y, lx + 22, y + 18], fill=col[g], outline="black")
        n_top = sum(1 for p in parts if p["group"] == g and p["side"] == "F")
        n_bot = sum(1 for p in parts if p["group"] == g and p["side"] == "B")
        d.text((lx + 30, y), f"{g}  ({n_top} top, {n_bot} bottom)", fill="black", font=f_mid)
    d.text((lx, 60 + len(groups) * 26), "red outline = keep-out", fill=(220, 0, 0), font=f_mid)
    img.save(os.path.join(OUT, "group_map.png"))
    print("wrote", os.path.join(OUT, "group_map.png"))


if __name__ == "__main__":
    main()
