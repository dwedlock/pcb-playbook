"""Gate B plane map: L2 and L5 filled zones coloured by net (one colour per rail, GND grey), with the board edge and the
L1/L6 power tracks drawn over L5 thin. Reads gateB/copper.json. System Python + Pillow."""
import colorsys
import json
import os

from PIL import Image, ImageDraw, ImageFont

PRJ = os.environ.get("PCB_PROJECT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(PRJ, "gateB")
S, M = 14.0, 30


def font(n):
    for f in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, n)
        except OSError:
            pass
    return ImageFont.load_default()


def main():
    d = json.load(open(os.path.join(OUT, "copper.json")))
    x0, y0, x1, y1 = d["edge"]
    w, h = int((x1 - x0) * S) + 2 * M, int((y1 - y0) * S) + 2 * M + 40
    # every layer with zones, in stack order (cs_core: the L1 links, L2 GND, L5 islands, the L6 trunks; cs_io: its pours)
    order = sorted({z["layer"] for z in d["zones"]}, key=lambda n: int(n[1]) if n[1].isdigit() else 99)
    layers = list(d["zones"])
    nets = sorted({z["net"] for z in layers if z["net"] != "GND"})
    col = {n: tuple(int(255 * c) for c in colorsys.hsv_to_rgb(i / max(1, len(nets)), 0.55, 0.95)) for i, n in enumerate(nets)}
    col["GND"] = (200, 200, 200)
    img = Image.new("RGB", (len(order) * w + 300, h), "white")
    dr = ImageDraw.Draw(img)
    f, fb = font(13), font(20)

    def P(x, y, off):
        return off + M + (x - x0) * S, M + 40 + (y - y0) * S

    for k, lay in enumerate(order):
        off = k * w
        dr.text((off + M, 6), lay.replace("_", " "), fill="black", font=fb)
        for z in [z for z in layers if z["layer"] == lay]:
            dr.polygon([P(x, y, off) for x, y in z["pts"]], fill=col[z["net"]])
            for hole in z["holes"]:
                dr.polygon([P(x, y, off) for x, y in hole], fill="white")
        if lay == "L5_Power_Islands" or len(order) <= 2:
            for t in d["tracks"]:
                if not t["via"] and t["net"] and (t["layer"] == lay if len(order) <= 2 else
                                                  t["layer"] in ("L1_Top_Signal_Parts", "L6_Bottom_Signal", "L8_Bottom_Signal")):
                    dr.line([P(*t["a"], off), P(*t["b"], off)], fill=(0, 0, 0) if t["layer"].startswith("L1") else (90, 90, 160), width=1)
        dr.rectangle([P(x0, y0, off), P(x1, y1, off)], outline="black", width=2)
    for z in [z for z in layers if z["net"] not in ("GND",)]:
        xs, ys = [p[0] for p in z["pts"]], [p[1] for p in z["pts"]]
        if (max(xs) - min(xs)) * (max(ys) - min(ys)) > 25:
            cx, cy = P(sum(xs) / len(xs), sum(ys) / len(ys), order.index(z["layer"]) * w)
            dr.text((cx, cy), z["net"], fill="black", font=f, anchor="mm", stroke_width=2, stroke_fill="white")
    lx = len(order) * w + 10
    dr.text((lx, 6), "Nets", fill="black", font=fb)
    for i, n in enumerate(["GND"] + nets):
        dr.rectangle([lx, 40 + i * 20, lx + 16, 54 + i * 20], fill=col[n], outline="black")
        dr.text((lx + 24, 40 + i * 20), n, fill="black", font=f)
    dr.text((lx, 50 + (len(nets) + 1) * 20), "lines on L5: L1 (black) / L6 (blue)\npower tracks", fill="black", font=f)
    img.save(os.path.join(OUT, "plane_map.png"))
    print("wrote plane_map.png")


if __name__ == "__main__":
    main()
